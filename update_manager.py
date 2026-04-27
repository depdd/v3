"""
增量更新模块 - 从东方财富网和巨潮资讯网获取数据并更新本地数据库
"""
import time
import logging
import requests as req_lib
import pandas as pd
import pdfplumber
import re
import io
from datetime import datetime
from typing import Optional

import db_manager
import price_calculator

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

EM_API_URL = "https://datacenter-web.eastmoney.com/api/data/v1/get"
CNINFO_SEARCH_URL = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
CNINFO_PDF_BASE = "https://static.cninfo.com.cn"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': '*/*',
    'Referer': 'https://data.eastmoney.com/gphg/hglist.html',
}


def fetch_em_data() -> pd.DataFrame:
    logger.info("正在从东方财富网获取回购数据...")
    
    params = {
        "sortColumns": "UPD,DIM_DATE,DIM_SCODE",
        "sortTypes": "-1,-1,-1",
        "pageSize": "500",
        "pageNumber": "1",
        "reportName": "RPTA_WEB_GETHGLIST_NEW",
        "columns": "ALL",
        "source": "WEB",
    }
    
    try:
        session = req_lib.Session()
        session.headers.update(HEADERS)
        
        r = session.get(EM_API_URL, params=params, timeout=30)
        data_json = r.json()
        
        total_page = data_json.get("result", {}).get("pages", 0)
        all_rows = data_json.get("result", {}).get("data", [])
        logger.info(f"第1页获取到 {len(all_rows)} 条，共 {total_page} 页")
        
        for page in range(2, int(total_page) + 1):
            params.update({"pageNumber": page})
            for attempt in range(3):
                try:
                    time.sleep(0.3)
                    r = session.get(EM_API_URL, params=params, timeout=30)
                    dj = r.json()
                    rows = dj.get("result", {}).get("data", [])
                    if rows:
                        all_rows.extend(rows)
                    logger.info(f"第{page}页获取到 {len(rows)} 条")
                    break
                except Exception as e:
                    logger.warning(f"第{page}页第{attempt+1}次尝试失败: {e}")
                    time.sleep(2)
        
        df = pd.DataFrame(all_rows)
        logger.info(f"成功从东方财富网获取 {len(df)} 条回购记录")
        return df
        
    except Exception as e:
        logger.error(f"获取东方财富数据失败: {e}")
        return None


PROGRESS_MAP = {
    "001": "董事会预案",
    "002": "股东大会通过",
    "003": "股东大会否决",
    "004": "实施中",
    "005": "停止实施",
    "006": "完成实施",
    "007": "已过期",
    "008": "已失效",
}


def map_status(progress_code: str) -> str:
    if not progress_code:
        return 'pending'
    
    progress_code = str(progress_code).strip()
    
    if progress_code == '006':
        return 'completed'
    elif progress_code == '004':
        return 'ongoing'
    else:
        return 'pending'


def process_em_row(row: dict) -> dict:
    progress_code = str(row.get('REPURPROGRESS', '')).strip()
    progress_str = PROGRESS_MAP.get(progress_code, progress_code)
    
    def safe_float(val):
        if val is None:
            return 0.0
        try:
            return float(val)
        except:
            return 0.0
    
    actual_amount = safe_float(row.get('REPURAMOUNT'))
    actual_shares = safe_float(row.get('REPURNUM'))
    plan_amount_min = safe_float(row.get('REPURAMOUNTLOWER'))
    plan_amount_max = safe_float(row.get('REPURAMOUNTLIMIT'))
    plan_shares_min = safe_float(row.get('REPURNUMLOWER'))
    plan_shares_max = safe_float(row.get('REPURNUMCAP'))
    avg_price = safe_float(row.get('HGJG_VAG'))
    plan_price_lower = safe_float(row.get('REPURPRICELOWER'))
    plan_price_upper = safe_float(row.get('REPURPRICECAP'))
    actual_price_min = safe_float(row.get('REPURPRICELOWER1'))
    actual_price_max = safe_float(row.get('REPURPRICECAP1'))
    latest_price = safe_float(row.get('NEWPRICE'))
    price_change = safe_float(row.get('RCHANGE1DCP'))
    
    stock_code = str(row.get('DIM_SCODE', '')).zfill(6)
    
    progress_percent = 0.0
    if progress_code == '006':
        progress_percent = 100.0
    elif progress_code == '004':
        plan_shares_max = safe_float(row.get('REPURNUMCAP'))
        plan_amount_max = safe_float(row.get('REPURAMOUNTLIMIT'))
        
        if actual_shares > 0 and plan_shares_max > 0:
            shares_progress = min((actual_shares / plan_shares_max) * 100, 100.0)
            
            if actual_amount > 0 and plan_amount_max > 0:
                avg_price = actual_amount / actual_shares
                remaining_shares = plan_shares_max - actual_shares
                projected_total = actual_amount + remaining_shares * avg_price
                
                if projected_total > plan_amount_max and remaining_shares > 0:
                    max_shares_by_amount = plan_amount_max / avg_price if avg_price > 0 else plan_shares_max
                    progress_percent = min((actual_shares / max_shares_by_amount) * 100, 100.0)
                else:
                    progress_percent = shares_progress
            else:
                progress_percent = shares_progress
        elif actual_amount > 0 and plan_amount_max > 0:
            progress_percent = min((actual_amount / plan_amount_max) * 100, 100.0)
    
    return {
        'stock_code': stock_code,
        'stock_name': row.get('SECURITYSHORTNAME', ''),
        'dim_date': str(row.get('DIM_DATE', '')).split(' ')[0] if row.get('DIM_DATE') else '',
        'status': map_status(progress_code),
        'status_raw': progress_str,
        'implementation_status': progress_str,
        'progress': progress_percent,
        
        'plan_amount_high': plan_amount_max,
        'plan_amount_low': plan_amount_min,
        'plan_amount_min': plan_amount_min,
        'plan_amount_max': plan_amount_max,
        'plan_shares_min': plan_shares_min,
        'plan_shares_max': plan_shares_max,
        'plan_price_lower': plan_price_lower,
        'plan_price_upper': plan_price_upper,
        
        'repurchase_amount': actual_amount,
        'repurchase_quantity': actual_shares,
        'actual_amount': actual_amount,
        'actual_shares': actual_shares,
        'avg_price': avg_price,
        'actual_price_min': actual_price_min,
        'actual_price_max': actual_price_max,
        'repurchase_price_high': actual_price_max,
        'repurchase_price_low': actual_price_min,
        
        'finish_date': str(row.get('FINISHDATE', '')).split(' ')[0] if row.get('FINISHDATE') else None,
        'update_date': str(row.get('UPDATEDATE', '')).split(' ')[0] if row.get('UPDATEDATE') else '',
        'start_date': str(row.get('REPURSTARTDATE', '')).split(' ')[0] if row.get('REPURSTARTDATE') else None,
        'repurchase_end_date': str(row.get('REPURENDDATE', '')).split(' ')[0] if row.get('REPURENDDATE') else None,
        
        'purpose': row.get('REPUROBJECTIVE', ''),
        'repurchase_purpose': row.get('REPUROBJECTIVE', ''),
        'repurchase_remark': row.get('BZ', '') or row.get('REMARK', ''),
        'share_type': row.get('SHARETYPE', ''),
        
        'latest_price': latest_price,
        'price_change': price_change,
        
        'eastmoney_url': f"https://data.eastmoney.com/gphg/{stock_code}.html",
        
        'cancel_quantity': None,
        'cancel_ratio': None,
        'cancel_amount': None,
        'cancel_price': None,
        'cancel_date': None,
        'cancel_after_total': None,
        'cninfo_pdf_url': None,
        
        'raw_data': row
    }


def search_cninfo_pdf(stock_code: str, stock_name: str) -> Optional[str]:
    search_keywords = [
        '回购注销',
        '注销股份减少注册资本',
        '减少注册资本',
    ]
    
    title_priority = [
        ('注销完成', 1),
        ('注销实施完成', 2),
        ('注销完成暨', 3),
        ('回购股份注销', 4),
        ('注销回购', 5),
        ('回购注销', 6),
        ('注销股份减少注册资本', 7),
        ('减少注册资本', 8),
    ]
    
    all_matched_announcements = []
    
    for keyword in search_keywords:
        try:
            post_data = {
                'stock': '',
                'tabName': 'fulltext',
                'pageSize': 30,
                'pageNum': 1,
                'column': 'szse',
                'category': '',
                'seDate': '2026-01-01 ~ ' + datetime.now().strftime('%Y-%m-%d'),
                'searchkey': f'{stock_code} {keyword}',
                'sortName': 'pubdate',
                'sortType': 'desc',
            }
            
            headers = HEADERS.copy()
            headers['Referer'] = 'https://www.cninfo.com.cn/'
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
            
            r = req_lib.post(CNINFO_SEARCH_URL, data=post_data, headers=headers, timeout=10)
            data = r.json()
            
            announcements = data.get('announcements') or []
            
            for ann in announcements:
                title = ann.get('announcementTitle', '')
                code = ann.get('secCode', '')
                adjunct_url = ann.get('adjunctUrl', '')
                announcement_time = ann.get('announcementTime', 0)
                
                if code == stock_code and adjunct_url:
                    if '注销' in title or '减少注册资本' in title:
                        priority = 99
                        for keyword_text, pri in title_priority:
                            if keyword_text in title:
                                priority = pri
                                break
                        
                        from datetime import datetime as dt
                        if announcement_time:
                            pub_date = dt.fromtimestamp(announcement_time / 1000).strftime('%Y-%m-%d')
                        else:
                            pub_date = ''
                        
                        all_matched_announcements.append({
                            'title': title,
                            'url': f"{CNINFO_PDF_BASE}/{adjunct_url}",
                            'pub_date': pub_date,
                            'priority': priority,
                        })
            
            if all_matched_announcements:
                break
            
            time.sleep(0.1)
            
        except Exception as e:
            logger.debug(f"CNINFO搜索失败 {stock_code}: {e}")
            continue
    
    if not all_matched_announcements:
        return None
    
    unique_announcements = {}
    for ann in all_matched_announcements:
        url = ann['url']
        if url not in unique_announcements or ann['priority'] < unique_announcements[url]['priority']:
            unique_announcements[url] = ann
    
    sorted_announcements = sorted(unique_announcements.values(), key=lambda x: (x['priority'], -int(x['pub_date'].replace('-', '') if x['pub_date'] else '0')))
    
    if sorted_announcements:
        best_match = sorted_announcements[0]
        logger.debug(f"{stock_code} 选择公告: {best_match['title']} (优先级:{best_match['priority']})")
        return best_match['url']
    
    return None


def extract_cancel_info_from_pdf(pdf_url: str) -> dict:
    result = {
        'cancel_quantity': None,
        'cancel_ratio': None,
        'cancel_amount': None,
        'cancel_price': None,
        'cancel_date': None,
        'cancel_after_total': None,
    }
    
    try:
        headers = HEADERS.copy()
        headers['Referer'] = 'https://www.cninfo.com.cn/'
        
        r = req_lib.get(pdf_url, headers=headers, timeout=30)
        
        if r.content[:4] != b'%PDF':
            logger.debug(f"PDF下载失败或不是有效PDF: {pdf_url}")
            return result
        
        with pdfplumber.open(io.BytesIO(r.content)) as pdf:
            full_text = ""
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    full_text += text + "\n"
        
        patterns = {
            'cancel_quantity': [
                (r'注销股份数量[：:]\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'注销股份数[：:]\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'本次注销.*?([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'共计注销.*?([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'合计注销.*?([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'已注销.*?([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'拟注销.*?([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'注销.*?([\d,.]+)\s*(万股?|股)', 'quantity'),
            ],
            'cancel_ratio': [
                (r'占公司总股本.*?比例[：:]\s*([\d.]+)%', 'ratio'),
                (r'占.*?总股本.*?比例[：:]\s*([\d.]+)%', 'ratio'),
                (r'占.*?总股本.*?([\d.]+)%', 'ratio'),
                (r'注销比例[：:]\s*([\d.]+)%', 'ratio'),
                (r'占公司总股本.*?([\d.]+)%', 'ratio'),
            ],
            'cancel_amount': [
                (r'注销金额[：:]\s*([\d,.]+)\s*(万?元)', 'amount'),
                (r'注销.*?金额[：:]\s*([\d,.]+)\s*(万?元)', 'amount'),
                (r'回购.*?金额[：:]\s*([\d,.]+)\s*(万?元)', 'amount'),
                (r'回购资金总额[：:]\s*([\d,.]+)\s*(万?元)', 'amount'),
                (r'使用资金总额[：:]\s*([\d,.]+)\s*(万?元)', 'amount'),
                (r'支付总金额[：:]\s*([\d,.]+)\s*(万?元)', 'amount'),
                (r'累计支付.*?([\d,.]+)\s*(万?元)', 'amount'),
            ],
            'cancel_price': [
                (r'注销均价[：:]\s*([\d.]+)\s*元', 'price'),
                (r'回购均价[：:]\s*([\d.]+)\s*元', 'price'),
                (r'成交.*?均价[：:]\s*([\d.]+)\s*元', 'price'),
                (r'回购.*?价格[：:]\s*([\d.]+)\s*元', 'price'),
                (r'平均价格[：:]\s*([\d.]+)\s*元', 'price'),
            ],
            'cancel_date': [
                (r'注销完成日期[：:]\s*(\d{4}[-年/]\d{1,2}[-月/]\d{1,2})', 'date'),
                (r'注销日期[：:]\s*(\d{4}[-年/]\d{1,2}[-月/]\d{1,2})', 'date'),
                (r'完成日期[：:]\s*(\d{4}[-年/]\d{1,2}[-月/]\d{1,2})', 'date'),
                (r'实施完成日[：:]\s*(\d{4}[-年/]\d{1,2}[-月/]\d{1,2})', 'date'),
                (r'于\s*(\d{4}[-年/]\d{1,2}[-月/]\d{1,2}).*?注销完成', 'date'),
                (r'于\s*(\d{4}[-年/]\d{1,2}[-月/]\d{1,2}).*?完成', 'date'),
            ],
            'cancel_after_total': [
                (r'注销后.*?总股本[：:]\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'注销后.*?总股本变更为\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'注销后.*?股本变更为\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'总股本变更为\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
                (r'变更后.*?总股本[：:]\s*([\d,.]+)\s*(万股?|股)', 'quantity'),
            ],
        }
        
        for field, pattern_list in patterns.items():
            for pattern_info in pattern_list:
                pattern = pattern_info[0]
                value_type = pattern_info[1]
                
                match = re.search(pattern, full_text, re.IGNORECASE)
                if match:
                    try:
                        value = match.group(1).replace(',', '')
                        
                        if value_type == 'quantity':
                            unit = match.group(2) if len(match.groups()) > 1 else '股'
                            num_value = float(value)
                            if unit == '万股':
                                result[field] = num_value
                            elif unit == '股':
                                result[field] = num_value / 10000
                            else:
                                result[field] = num_value / 10000
                        
                        elif value_type == 'amount':
                            unit = match.group(2) if len(match.groups()) > 1 else '元'
                            num_value = float(value)
                            if unit == '万元':
                                result[field] = num_value
                            elif unit == '元':
                                result[field] = num_value / 10000
                            else:
                                result[field] = num_value / 10000
                        
                        elif value_type == 'ratio':
                            result[field] = float(value)
                        
                        elif value_type == 'price':
                            result[field] = float(value)
                        
                        elif value_type == 'date':
                            date_value = value.replace('年', '-').replace('月', '-').replace('/', '-')
                            result[field] = date_value
                        
                        break
                    except Exception as e:
                        logger.debug(f"解析字段 {field} 失败: {e}")
                        continue
        
        return result
        
    except Exception as e:
        logger.debug(f"PDF解析失败 {pdf_url}: {e}")
        return result


def update_from_em():
    df = fetch_em_data()
    
    if df is None or len(df) == 0:
        logger.error("获取数据失败，更新中止")
        return 0, 0
    
    added = 0
    updated = 0
    
    logger.info("正在处理数据并更新数据库...")
    
    for idx, row in df.iterrows():
        row_dict = row.to_dict()
        data = process_em_row(row_dict)
        
        action = db_manager.insert_or_update_plan(data)
        
        if action == 'inserted':
            added += 1
        else:
            updated += 1
        
        if (idx + 1) % 500 == 0:
            logger.info(f"已处理 {idx + 1}/{len(df)} 条...")
    
    db_manager.log_update(len(df), added, updated, 'success')
    logger.info(f"更新完成: 新增 {added} 条，更新 {updated} 条")
    
    return added, updated


def update_cninfo_pdfs(status_filter=None):
    logger.info("正在从巨潮资讯网获取PDF链接...")
    
    all_plans = db_manager.get_all_plans()
    
    if status_filter:
        plans = [p for p in all_plans if p.get('status') == status_filter]
        logger.info(f"筛选状态: {status_filter}，共 {len(plans)} 条")
    else:
        plans = all_plans
    
    updated = 0
    
    for i, plan in enumerate(plans):
        if plan.get('cninfo_pdf_url'):
            continue
        
        stock_code = plan.get('stock_code')
        stock_name = plan.get('stock_name')
        
        pdf_url = search_cninfo_pdf(stock_code, stock_name)
        
        if pdf_url:
            db_manager.update_pdf_url_only(
                stock_code,
                plan.get('dim_date'),
                plan.get('plan_amount_high'),
                pdf_url
            )
            updated += 1
            if updated % 50 == 0:
                logger.info(f"已找到 {updated} 个PDF链接...")
        else:
            logger.debug(f"[{i+1}/{len(plans)}] {stock_code} {stock_name} - 未找到PDF")
        
        time.sleep(0.2)
    
    logger.info(f"PDF链接更新完成: 更新 {updated} 条")
    return updated


def parse_unparsed_pdfs():
    logger.info("正在解析未处理的PDF...")
    
    unparsed = db_manager.get_unparsed_pdfs()
    
    if not unparsed:
        logger.info("没有需要解析的PDF")
        return 0
    
    parsed = 0
    
    for i, item in enumerate(unparsed):
        pdf_url = item.get('cninfo_pdf_url')
        
        if not pdf_url:
            continue
        
        logger.info(f"[{i+1}/{len(unparsed)}] 正在解析: {item.get('stock_code')} {item.get('stock_name')}")
        
        cancel_data = extract_cancel_info_from_pdf(pdf_url)
        cancel_data['cninfo_pdf_url'] = pdf_url
        
        db_manager.update_cancel_fields(
            item.get('stock_code'),
            item.get('dim_date'),
            item.get('plan_amount_high'),
            cancel_data
        )
        
        parsed += 1
        time.sleep(0.5)
    
    logger.info(f"PDF解析完成: 解析 {parsed} 条")
    return parsed


def calculate_all_returns(incremental=True):
    logger.info("正在计算已完成股票的收益率...")
    
    if incremental:
        uncalculated = db_manager.get_uncalculated_returns()
        logger.info(f"增量模式: 共 {len(uncalculated)} 条未计算记录")
        
        if not uncalculated:
            logger.info("没有需要计算的记录")
            return 0
    else:
        all_plans = db_manager.get_all_plans()
        uncalculated = [p for p in all_plans if p.get('status') == 'completed' and p.get('finish_date')]
        logger.info(f"全量模式: 共 {len(uncalculated)} 条已完成记录")
    
    results = price_calculator.calculate_returns_batch(uncalculated)
    
    if results:
        updated = db_manager.batch_update_returns(results)
        logger.info(f"收益率计算完成: 更新 {updated} 条")
        return updated
    else:
        logger.info("没有可更新的记录")
        return 0


def full_update(quick_mode=True):
    logger.info("="*60)
    logger.info("开始全量更新")
    logger.info("="*60)
    
    added, updated = update_from_em()
    
    if quick_mode:
        logger.info("快速模式: 只更新东方财富网数据")
    else:
        logger.info("完整模式: 计算收益率数据")
        calculate_all_returns()
    
    stats = db_manager.get_stats()
    logger.info("="*60)
    logger.info(f"更新完成，当前数据统计:")
    logger.info(f"  总计: {stats['total']} 条")
    logger.info(f"  已完成: {stats['completed']} 条")
    logger.info(f"  进行中: {stats['ongoing']} 条")
    logger.info(f"  未回购: {stats['pending']} 条")
    logger.info("="*60)
    
    return stats


if __name__ == '__main__':
    import sys
    db_manager.init_database()
    
    calc_returns = '--calc-returns' in sys.argv or '-c' in sys.argv
    full_calc = '--full-calc' in sys.argv
    full_mode = '--full' in sys.argv or '-f' in sys.argv
    
    if calc_returns:
        print("收益率计算模式(增量): 只计算未计算的股票")
        calculate_all_returns(incremental=True)
    elif full_calc:
        print("收益率计算模式(全量): 重新计算所有股票")
        calculate_all_returns(incremental=False)
    elif full_mode:
        print("完整更新模式: 将计算收益率数据")
        full_update(quick_mode=False)
    else:
        print("快速更新模式: 只更新东方财富网数据")
        full_update(quick_mode=True)

#python update_manager.py --calc-returns   # 增量计算（只算未计算的）
#python update_manager.py --full-calc      # 全量计算（重新计算所有）