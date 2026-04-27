"""
收益率计算模块 - 获取股票历史价格并计算收益率
使用akshare获取K线数据，numpy加速计算
支持：沪市、深市、创业板、科创板、北交所
"""
import logging
import numpy as np
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple

import akshare as ak

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

INDEX_MAP = {
    'sh': 'sh000001',
    'sz': 'sz399001',
    'cy': 'sz399006',
    'kc': 'sh000688',
    'bj': 'bj899050',
}

INDEX_CACHE = {}


def get_market_type(stock_code: str) -> str:
    if stock_code.startswith('60'):
        return 'sh'
    elif stock_code.startswith('00'):
        return 'sz'
    elif stock_code.startswith('30'):
        return 'cy'
    elif stock_code.startswith('68'):
        return 'kc'
    elif stock_code.startswith('92') or stock_code.startswith('82') or stock_code.startswith('83') or stock_code.startswith('87') or stock_code.startswith('43') or stock_code.startswith('8') or stock_code.startswith('4'):
        return 'bj'
    elif stock_code.startswith('6'):
        return 'sh'
    else:
        return 'sz'


def get_index_code(stock_code: str) -> str:
    market = get_market_type(stock_code)
    return INDEX_MAP.get(market, 'sh000001')


def get_stock_kline(stock_code: str, start_date: str, end_date: str) -> Optional[np.ndarray]:
    try:
        market = get_market_type(stock_code)
        
        if market == 'bj':
            df = ak.stock_zh_a_hist(
                symbol=stock_code,
                period='daily',
                start_date=start_date.replace('-', ''),
                end_date=end_date.replace('-', ''),
                adjust='qfq'
            )
            
            if df is None or df.empty:
                return None
            
            result = []
            for _, row in df.iterrows():
                date_str = str(row['日期'])
                if len(date_str) == 8:
                    date_str = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
                close = float(row['收盘'])
                volume = float(row.get('成交量', row.get('成交额', 1)))
                
                if close <= 0:
                    continue
                if volume <= 0:
                    continue
                
                result.append((date_str[:10], close))
            
            if not result:
                return None
            
            return np.array(result, dtype=[('date', 'U10'), ('close', 'f8')])
        
        if stock_code.startswith('6'):
            symbol = f"sh{stock_code}"
        elif stock_code.startswith('0') or stock_code.startswith('3'):
            symbol = f"sz{stock_code}"
        else:
            symbol = f"sh{stock_code}"
        
        df = ak.stock_zh_a_daily(
            symbol=symbol,
            start_date=start_date.replace('-', ''),
            end_date=end_date.replace('-', '')
        )
        
        if df is None or df.empty:
            return None
        
        result = []
        for _, row in df.iterrows():
            date_str = str(row['date'])
            if len(date_str) == 8:
                date_str = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
            close = float(row['close'])
            volume = float(row.get('volume', row.get('amount', 1)))
            
            if close <= 0:
                continue
            if volume <= 0:
                continue
            
            result.append((date_str[:10], close))
        
        if not result:
            return None
        
        return np.array(result, dtype=[('date', 'U10'), ('close', 'f8')])
    
    except Exception as e:
        logger.debug(f"获取K线失败 {stock_code}: {e}")
        return None


def get_index_kline(index_code: str, start_date: str, end_date: str) -> Optional[np.ndarray]:
    global INDEX_CACHE
    
    cache_key = f"{index_code}_{start_date}_{end_date}"
    if cache_key in INDEX_CACHE:
        return INDEX_CACHE[cache_key]
    
    try:
        df = ak.stock_zh_index_daily(symbol=index_code)
        
        if df is None or df.empty:
            return None
        
        start_str = start_date
        end_str = end_date
        
        df['date'] = df['date'].astype(str)
        df = df[(df['date'] >= start_str) & (df['date'] <= end_str)]
        
        result = []
        for _, row in df.iterrows():
            date_str = str(row['date'])
            if len(date_str) == 8:
                date_str = f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:8]}"
            close = float(row['close'])
            
            if close <= 0:
                continue
            
            result.append((date_str, close))
        
        if not result:
            return None
        
        arr = np.array(result, dtype=[('date', 'U10'), ('close', 'f8')])
        INDEX_CACHE[cache_key] = arr
        return arr
    
    except Exception as e:
        logger.debug(f"获取大盘K线失败 {index_code}: {e}")
        return None


def calculate_returns(stock_code: str, finish_date: str) -> Optional[Dict]:
    if not finish_date:
        return None
    
    try:
        t_date = datetime.strptime(finish_date, '%Y-%m-%d')
    except:
        return None
    
    today = datetime.now()
    max_days_needed = 60
    
    start_date = (t_date - timedelta(days=15)).strftime('%Y-%m-%d')
    end_date = min((t_date + timedelta(days=max_days_needed)), today).strftime('%Y-%m-%d')
    
    stock_klines = get_stock_kline(stock_code, start_date, end_date)
    if stock_klines is None or len(stock_klines) == 0:
        logger.debug(f"{stock_code} 无法获取股票K线")
        return None
    
    index_code = get_index_code(stock_code)
    index_klines = get_index_kline(index_code, start_date, end_date)
    if index_klines is None or len(index_klines) == 0:
        logger.debug(f"{stock_code} 无法获取大盘K线 {index_code}")
        return None
    
    stock_dates = stock_klines['date']
    stock_closes = stock_klines['close']
    index_dates = index_klines['date']
    index_closes = index_klines['close']
    
    stock_dict = dict(zip(stock_dates, stock_closes))
    index_dict = dict(zip(index_dates, index_closes))
    
    t_date_str = t_date.strftime('%Y-%m-%d')
    
    if t_date_str not in stock_dict:
        trading_dates = sorted([d for d in stock_dates if d >= t_date_str])
        if not trading_dates:
            return None
        t_date_str = trading_dates[0]
    
    if t_date_str not in index_dict:
        trading_dates = sorted([d for d in index_dates if d >= t_date_str])
        if not trading_dates:
            return None
    
    t_stock_price = stock_dict.get(t_date_str)
    t_index_price = index_dict.get(t_date_str)
    
    if t_stock_price is None or t_stock_price <= 0:
        return None
    if t_index_price is None or t_index_price <= 0:
        return None
    
    t_stock_idx = np.where(stock_dates == t_date_str)[0]
    if len(t_stock_idx) == 0:
        return None
    t_stock_idx = t_stock_idx[0]
    
    result = {}
    
    for days, prefix in [(5, '5'), (10, '10'), (20, '20'), (30, '30')]:
        target_idx = t_stock_idx + days
        
        if target_idx >= len(stock_dates):
            result[f'return_{prefix}_stock'] = None
            result[f'return_{prefix}_index'] = None
            result[f'return_{prefix}_excess'] = None
            continue
        
        target_date = stock_dates[target_idx]
        
        stock_close = stock_dict.get(target_date)
        if stock_close is None or stock_close <= 0:
            result[f'return_{prefix}_stock'] = None
            result[f'return_{prefix}_index'] = None
            result[f'return_{prefix}_excess'] = None
            continue
        
        index_close = index_dict.get(target_date)
        if index_close is None or index_close <= 0:
            result[f'return_{prefix}_stock'] = None
            result[f'return_{prefix}_index'] = None
            result[f'return_{prefix}_excess'] = None
            continue
        
        stock_return = round((stock_close - t_stock_price) / t_stock_price * 100, 2)
        index_return = round((index_close - t_index_price) / t_index_price * 100, 2)
        excess_return = round(stock_return - index_return, 2)
        
        result[f'return_{prefix}_stock'] = stock_return
        result[f'return_{prefix}_index'] = index_return
        result[f'return_{prefix}_excess'] = excess_return
    
    return result


def calculate_returns_batch(stock_list: List[Dict]) -> List[Dict]:
    results = []
    total = len(stock_list)
    
    for i, item in enumerate(stock_list):
        stock_code = item.get('stock_code')
        stock_name = item.get('stock_name')
        finish_date = item.get('finish_date')
        unique_key = item.get('unique_key')
        
        if i % 100 == 0:
            logger.info(f"处理进度: {i}/{total}")
        
        if not finish_date:
            continue
        
        returns = calculate_returns(stock_code, finish_date)
        
        if returns:
            returns['unique_key'] = unique_key
            returns['stock_code'] = stock_code
            results.append(returns)
    
    return results


if __name__ == '__main__':
    print("测试收益率计算")
    print("="*60)
    
    test_cases = [
        ('920261', '一诺威', '2023-07-12'),
        ('688189', '南新制药', '2026-04-25'),
        ('300520', '科大国创', '2026-04-24'),
        ('002115', '三维通信', '2023-12-28'),
        ('600519', '贵州茅台', '2023-06-30'),
    ]
    
    for code, name, finish_date in test_cases:
        print(f"\n{code} {name} (完成日: {finish_date})")
        print(f"  市场类型: {get_market_type(code)}")
        print(f"  对应指数: {get_index_code(code)}")
        print("-"*40)
        
        result = calculate_returns(code, finish_date)
        
        if result:
            for days in [5, 10, 20, 30]:
                stock = result.get(f'return_{days}_stock')
                index = result.get(f'return_{days}_index')
                excess = result.get(f'return_{days}_excess')
                print(f"  T+{days}: 个股 {stock}% | 大盘 {index}% | 超额 {excess}%")
        else:
            print("  无法计算收益")
    
    print("\n" + "="*60)
