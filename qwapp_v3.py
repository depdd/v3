"""
股票回购注销查询系统 V3 - 表格版

架构说明：
- qwapp_v3.py: Flask Web服务，提供路由和API接口
- db_manager.py: 数据库操作模块，负责SQLite的增删改查
- update_manager.py: 数据更新模块，负责从东方财富网和巨潮资讯获取数据

数据流程：
1. update_manager 从外部API获取数据并存入SQLite
2. 用户访问网页时，qwapp_v3 从SQLite读取数据返回给前端
"""
import logging
from datetime import datetime
from flask import Flask, render_template, jsonify, request

import db_manager
import update_manager

# 配置日志输出格式和级别
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 创建Flask应用实例
app = Flask(__name__)

# 默认起始日期，用于筛选数据
DEFAULT_START_DATE = '2026-01-01'


def format_plan_for_api(plan: dict) -> dict:
    """
    将数据库中的原始数据格式化为前端API需要的格式
    
    功能：
    1. 字段名映射：把数据库字段名转换成前端需要的字段名
    2. 收益数据：返回T+5/T+10/T+20/T+30的个股收益、大盘收益、超额收益
    3. 数据清洗：处理空值，提供默认值
    
    参数：
        plan: 从数据库读取的单条回购计划数据（字典格式）
    
    返回：
        格式化后的字典，包含前端需要的所有字段
    """
    # 返回格式化后的数据字典
    return {
        # 基本信息
        'stock_code': plan.get('stock_code', ''),
        'stock_name': plan.get('stock_name', ''),
        
        # 状态信息
        'status': plan.get('status', 'pending'),
        'status_raw': plan.get('status_raw', ''),
        'implementation_status': plan.get('implementation_status', plan.get('status_raw', '')),
        'progress': plan.get('progress', 0),
        
        # 日期信息
        'dim_date': plan.get('dim_date', ''),
        'latest_announcement_date': plan.get('update_date', ''),
        'repurchase_finish_date': plan.get('finish_date', ''),
        'start_date': plan.get('start_date', ''),
        'repurchase_end_date': plan.get('repurchase_end_date', ''),
        'announcement_date': plan.get('update_date', ''),
        
        # 回购计划数据
        'plan_amount_min': plan.get('plan_amount_min') or plan.get('plan_amount_low'),
        'plan_amount_max': plan.get('plan_amount_max') or plan.get('plan_amount_high'),
        'plan_shares_min': plan.get('plan_shares_min'),
        'plan_shares_max': plan.get('plan_shares_max'),
        'plan_price_lower': plan.get('plan_price_lower'),
        'plan_price_upper': plan.get('plan_price_upper'),
        
        # 实际回购数据
        'actual_shares': plan.get('actual_shares') or plan.get('repurchase_quantity'),
        'actual_amount': plan.get('actual_amount') or plan.get('repurchase_amount'),
        'avg_price': plan.get('avg_price'),
        'actual_price_min': plan.get('actual_price_min') or plan.get('repurchase_price_low'),
        'actual_price_max': plan.get('actual_price_max') or plan.get('repurchase_price_high'),
        
        # 收益数据 - T+5
        'return_5_stock': plan.get('return_5_stock'),
        'return_5_index': plan.get('return_5_index'),
        'return_5_excess': plan.get('return_5_excess'),
        
        # 收益数据 - T+10
        'return_10_stock': plan.get('return_10_stock'),
        'return_10_index': plan.get('return_10_index'),
        'return_10_excess': plan.get('return_10_excess'),
        
        # 收益数据 - T+20
        'return_20_stock': plan.get('return_20_stock'),
        'return_20_index': plan.get('return_20_index'),
        'return_20_excess': plan.get('return_20_excess'),
        
        # 收益数据 - T+30
        'return_30_stock': plan.get('return_30_stock'),
        'return_30_index': plan.get('return_30_index'),
        'return_30_excess': plan.get('return_30_excess'),
        
        # 其他信息
        'repurchase_purpose': plan.get('repurchase_purpose') or plan.get('purpose', ''),
        'repurchase_remark': plan.get('repurchase_remark', ''),
        'share_type': plan.get('share_type', ''),
        
        # 价格信息
        'latest_price': plan.get('latest_price'),
        'price_change': plan.get('price_change'),
        
        # 链接
        'eastmoney_url': plan.get('eastmoney_url', ''),
    }


@app.route('/')
def index():
    """
    首页路由 - 渲染主页面HTML
    
    功能：
    1. 获取当前日期，显示在页面上
    2. 获取最后更新时间，告诉用户数据新鲜度
    3. 渲染并返回index.html模板
    
    技术点：
        - Flask路由装饰器 @app.route()
        - render_template() 渲染Jinja2模板
        - datetime 获取当前时间
    
    返回：
        渲染后的HTML页面
    """
    current_date = datetime.now().strftime('%Y-%m-%d')
    last_update = db_manager.get_last_update_time()
    return render_template('index.html', current_date=current_date, last_update=last_update)


@app.route('/api/buyback/data', methods=['GET'])
def get_buyback_data():
    """
    获取回购数据API - 返回所有回购数据给前端
    
    功能：
    1. 从SQLite数据库读取所有回购计划
    2. 按状态分类：completed（已完成）、ongoing（进行中）、pending（预案）
    3. 格式化每条数据后返回JSON响应
    
    技术点：
        - Flask路由：@app.route() 定义API端点
        - jsonify()：将Python字典转换为JSON响应
        - 数据库查询：调用db_manager模块
        - 异常处理：try-except捕获错误
    
    请求方式：GET
    
    返回格式：
        {
            'status': 'success',
            'data': {
                'completed': [...],
                'ongoing': [...],
                'pending': [...]
            },
            'total_count': 总数,
            'stats': 统计信息,
            'last_update': 最后更新时间
        }
    """
    try:
        # 从数据库获取所有回购计划
        all_plans = db_manager.get_all_plans()
        
        # 按状态分类存储
        data = {
            'completed': [],   # 已完成回购
            'ongoing': [],     # 进行中
            'pending': []      # 预案阶段
        }
        
        # 遍历所有计划，按状态分类并格式化
        for plan in all_plans:
            status = plan.get('status', 'pending')
            if status in data:
                data[status].append(format_plan_for_api(plan))
        
        # 获取统计信息
        stats = db_manager.get_stats()
        
        # 返回JSON响应
        return jsonify({
            'status': 'success',
            'data': data,
            'data_source': '本地数据库',
            'total_count': stats['total'],
            'stats': stats,
            'last_update': db_manager.get_last_update_time()
        })
        
    except Exception as e:
        # 错误处理：记录日志并返回错误信息
        logger.error(f"获取数据错误: {e}")
        return jsonify({
            'status': 'error',
            'message': str(e),
            'data': {'completed': [], 'ongoing': [], 'pending': []}
        }), 500


@app.route('/api/buyback/search', methods=['GET'])
def search_buyback():
    """
    搜索回购数据API - 根据关键词或日期筛选数据
    
    功能：
    1. 支持按股票代码/名称关键词搜索
    2. 支持按日期范围筛选
    3. 返回符合条件的回购数据
    
    技术点：
        - request.args.get()：获取URL查询参数
        - 数据库查询：按条件筛选
        - 日期比较：字符串格式的日期比较
    
    请求参数：
        keyword: 搜索关键词（股票代码或名称）
        start_date: 开始日期
        end_date: 结束日期
    
    返回格式：
        与 get_buyback_data() 相同
    """
    # 获取请求参数
    keyword = request.args.get('keyword', '').strip()
    start_date = request.args.get('start_date', '').strip()
    end_date = request.args.get('end_date', '').strip()
    
    try:
        # 初始化结果容器
        data = {
            'completed': [],
            'ongoing': [],
            'pending': []
        }
        
        # 根据不同条件查询数据
        if keyword:
            # 关键词搜索
            plans = db_manager.search_plans(keyword)
        elif start_date or end_date:
            # 日期范围搜索
            plans = []
            for status in ['completed', 'ongoing', 'pending']:
                status_plans = db_manager.get_plans_by_date_range(
                    start_date or '2000-01-01',
                    end_date or '2099-12-31',
                    status
                )
                plans.extend(status_plans)
        else:
            # 无筛选条件，返回全部
            all_plans = db_manager.get_all_plans()
            plans = all_plans
        
        # 处理查询结果
        for plan in plans:
            status = plan.get('status', 'pending')
            # 添加到结果
            if status in data:
                data[status].append(format_plan_for_api(plan))
        
        return jsonify({
            'status': 'success',
            'data': data,
            'data_source': '本地数据库',
            'total_count': sum(len(data[s]) for s in ['completed', 'ongoing', 'pending']),
            'last_update': db_manager.get_last_update_time()
        })
        
    except Exception as e:
        logger.error(f"搜索失败: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/buyback/update', methods=['POST'])
def trigger_update():
    """
    手动触发数据更新API - 异步更新数据库
    
    功能：
    1. 接收前端的更新请求
    2. 启动后台线程执行数据更新
    3. 立即返回响应，不阻塞用户
    
    技术点：
        - threading.Thread：创建后台线程
        - 异步执行：更新任务在后台运行
        - 非阻塞响应：立即返回，不等待更新完成
    
    请求方式：POST
    
    返回格式：
        {
            'status': 'success',
            'message': '更新任务已启动'
        }
    """
    try:
        logger.info("手动触发数据更新...")
        
        # 创建后台线程执行更新任务
        # 使用线程的目的是：更新可能需要几分钟，不阻塞用户操作
        import threading
        thread = threading.Thread(target=update_manager.full_update)
        thread.start()
        
        return jsonify({
            'status': 'success',
            'message': '更新任务已启动，请稍后刷新页面'
        })
        
    except Exception as e:
        logger.error(f"触发更新失败: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/buyback/stats', methods=['GET'])
def get_stats():
    """
    获取统计数据API - 返回数据库统计信息
    
    功能：
    返回各状态的记录数量统计
    
    返回格式：
        {
            'status': 'success',
            'stats': {
                'total': 总数,
                'completed': 已完成数,
                'ongoing': 进行中数,
                'pending': 预案数,
                'last_update': 最后更新时间
            }
        }
    """
    try:
        stats = db_manager.get_stats()
        stats['last_update'] = db_manager.get_last_update_time()
        return jsonify({
            'status': 'success',
            'stats': stats
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/buyback/summary', methods=['GET'])
def get_return_summary():
    """
    获取收益汇总统计API - 返回筛选时间区间内的全样本统计
    
    功能：
    1. 获取筛选时间区间内的已完成股票
    2. 计算全样本平均收益和超额收益
    3. 返回T+5/T+10/T+20/T+30的统计数据
    """
    try:
        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        
        summary = db_manager.get_return_summary(
            start_date if start_date else None,
            end_date if end_date else None
        )
        
        return jsonify({
            'status': 'success',
            'data': summary
        })
        
    except Exception as e:
        logger.error(f"获取汇总统计失败: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/api/buyback/export', methods=['GET'])
def export_data():
    """
    导出数据API - 返回可导出的数据供前端下载
    
    功能：
    1. 根据筛选条件获取数据
    2. 格式化为Excel导出格式
    3. 返回JSON数据，前端转为Excel下载
    
    技术点：
        - 数据格式化：数值类型转换
        - 字段重命名：数据库字段转为中文表头
        - 空值处理：None转为空字符串
    
    请求参数：
        keyword: 搜索关键词
        start_date: 开始日期
        end_date: 结束日期
        status: 状态筛选
    
    返回格式：
        {
            'status': 'success',
            'data': [导出数据数组],
            'headers': [表头数组],
            'total': 总数
        }
    """
    try:
        # 获取请求参数
        keyword = request.args.get('keyword', '').strip()
        start_date = request.args.get('start_date', '').strip()
        end_date = request.args.get('end_date', '').strip()
        status_filter = request.args.get('status', 'completed').strip()
        
        # 根据条件查询数据
        if keyword:
            plans = db_manager.search_plans(keyword)
        elif start_date or end_date:
            # 日期范围搜索，只查询指定状态
            plans = db_manager.get_plans_by_date_range(
                start_date or '2000-01-01',
                end_date or '2099-12-31',
                status_filter
            )
        else:
            # 无日期筛选，按状态获取
            plans = db_manager.get_plans_by_status(status_filter)
        
        # 定义导出表头（中文）
        headers = ['股票代码', '股票简称', '状态', '公告日期', '最新更新', '回购完成日期', 
                   '计划金额上限(万元)', '计划金额下限(万元)', '已回购金额(万元)', '已回购数量(万股)',
                   '回购最高价(元)', '回购最低价(元)', '注销股份数量(万股)', '注销金额(万元)',
                   '注销均价(元)', '注销完成日期', '注销后总股本(万股)']
        
        # 数值格式化函数
        def format_num(val):
            if val is None or val == '':
                return ''
            try:
                return float(val)
            except:
                return val
        
        # 构建导出数据
        export_data = []
        for plan in plans:
            export_data.append({
                '股票代码': plan.get('stock_code', ''),
                '股票简称': plan.get('stock_name', ''),
                '状态': plan.get('status_raw', ''),
                '公告日期': plan.get('dim_date', ''),
                '最新更新': plan.get('update_date', ''),
                '回购完成日期': plan.get('finish_date', ''),
                '计划金额上限(万元)': format_num(plan.get('plan_amount_high')),
                '计划金额下限(万元)': format_num(plan.get('plan_amount_low')),
                '已回购金额(万元)': format_num(plan.get('repurchase_amount')),
                '已回购数量(万股)': format_num(plan.get('repurchase_quantity')),
                '回购最高价(元)': format_num(plan.get('repurchase_price_high')),
                '回购最低价(元)': format_num(plan.get('repurchase_price_low')),
                '注销股份数量(万股)': format_num(plan.get('cancel_quantity')),
                '注销金额(万元)': format_num(plan.get('cancel_amount')),
                '注销均价(元)': format_num(plan.get('cancel_price')),
                '注销完成日期': plan.get('cancel_date', ''),
                '注销后总股本(万股)': format_num(plan.get('cancel_after_total')),
            })
        
        return jsonify({
            'status': 'success',
            'data': export_data,
            'headers': headers,
            'total': len(export_data)
        })
        
    except Exception as e:
        logger.error(f"导出失败: {e}")
        return jsonify({'status': 'error', 'message': str(e)}), 500


if __name__ == '__main__':
    """
    程序入口 - 启动Flask Web服务
    
    执行流程：
    1. 打印启动信息
    2. 初始化数据库（创建表结构）
    3. 检查数据库是否有数据，为空则首次获取
    4. 显示当前数据统计
    5. 启动Web服务
    
    技术点：
        - Flask app.run()：启动开发服务器
        - host='0.0.0.0'：允许外部访问
        - port=5003：指定端口
        - debug=True：开启调试模式（代码修改自动重载）
    """
    print("="*60)
    print("股票回购注销查询系统 V3 (表格版)")
    print("数据来源: 东方财富网")
    print("="*60)
    
    # 初始化数据库表结构
    db_manager.init_database()
    
    # 检查数据库是否为空
    stats = db_manager.get_stats()
    if stats['total'] == 0:
        print("\n[提示] 数据库为空，正在初始化数据...")
        print("首次运行需要获取全部历史数据，请耐心等待...")
        # 首次运行，获取全部数据
        update_manager.full_update()
    
    # 显示当前数据统计
    print(f"\n当前数据: 总计 {stats['total']} 条")
    print(f"  已完成: {stats['completed']} 条")
    print(f"  进行中: {stats['ongoing']} 条")
    print(f"  未回购: {stats['pending']} 条")
    
    # 启动Flask Web服务
    app.run(host='0.0.0.0', port=5003, debug=True)
