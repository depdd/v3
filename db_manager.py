"""
数据库管理模块 - SQLite存储回购注销数据
"""
import sqlite3
import json
import logging
from datetime import datetime
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "repurchase_data.db"


def get_db_connection():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_database():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS repurchase_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            unique_key TEXT UNIQUE NOT NULL,
            stock_code TEXT NOT NULL,
            stock_name TEXT,
            dim_date TEXT,
            status TEXT,
            status_raw TEXT,
            implementation_status TEXT,
            progress REAL DEFAULT 0,
            plan_amount_high REAL,
            plan_amount_low REAL,
            plan_amount_min REAL,
            plan_amount_max REAL,
            plan_shares_min REAL,
            plan_shares_max REAL,
            plan_price_lower REAL,
            plan_price_upper REAL,
            repurchase_amount REAL,
            repurchase_quantity REAL,
            actual_amount REAL,
            actual_shares REAL,
            avg_price REAL,
            actual_price_min REAL,
            actual_price_max REAL,
            repurchase_price_high REAL,
            repurchase_price_low REAL,
            finish_date TEXT,
            update_date TEXT,
            start_date TEXT,
            repurchase_end_date TEXT,
            purpose TEXT,
            repurchase_purpose TEXT,
            repurchase_remark TEXT,
            share_type TEXT,
            latest_price REAL,
            price_change REAL,
            eastmoney_url TEXT,
            cancel_quantity REAL,
            cancel_ratio REAL,
            cancel_amount REAL,
            cancel_price REAL,
            cancel_date TEXT,
            cancel_after_total REAL,
            cninfo_pdf_url TEXT,
            cninfo_pdf_parsed INTEGER DEFAULT 0,
            return_5_stock REAL,
            return_5_index REAL,
            return_5_excess REAL,
            return_10_stock REAL,
            return_10_index REAL,
            return_10_excess REAL,
            return_20_stock REAL,
            return_20_index REAL,
            return_20_excess REAL,
            return_30_stock REAL,
            return_30_index REAL,
            return_30_excess REAL,
            raw_data TEXT,
            created_at TEXT,
            updated_at TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_stock_code ON repurchase_plans(stock_code)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_dim_date ON repurchase_plans(dim_date)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_status ON repurchase_plans(status)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_finish_date ON repurchase_plans(finish_date)
    ''')
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_update_date ON repurchase_plans(update_date)
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS update_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            update_time TEXT NOT NULL,
            records_fetched INTEGER,
            records_added INTEGER,
            records_updated INTEGER,
            status TEXT
        )
    ''')
    
    conn.commit()
    conn.close()
    logger.info(f"数据库初始化完成: {DB_PATH}")


def generate_unique_key(stock_code, dim_date, plan_amount_high=None):
    import math
    key = f"{stock_code}_{dim_date}"
    if plan_amount_high and not math.isnan(plan_amount_high):
        key += f"_{int(plan_amount_high)}"
    return key


def insert_or_update_plan(data: dict) -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    unique_key = generate_unique_key(
        data.get('stock_code'),
        data.get('dim_date'),
        data.get('plan_amount_high')
    )
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute('SELECT id FROM repurchase_plans WHERE unique_key = ?', (unique_key,))
    existing = cursor.fetchone()
    
    if existing:
        cursor.execute('''
            UPDATE repurchase_plans SET
                stock_name = ?,
                status = ?,
                status_raw = ?,
                implementation_status = ?,
                progress = ?,
                plan_amount_high = ?,
                plan_amount_low = ?,
                plan_amount_min = ?,
                plan_amount_max = ?,
                plan_shares_min = ?,
                plan_shares_max = ?,
                plan_price_lower = ?,
                plan_price_upper = ?,
                repurchase_amount = ?,
                repurchase_quantity = ?,
                actual_amount = ?,
                actual_shares = ?,
                avg_price = ?,
                actual_price_min = ?,
                actual_price_max = ?,
                repurchase_price_high = ?,
                repurchase_price_low = ?,
                finish_date = ?,
                update_date = ?,
                start_date = ?,
                repurchase_end_date = ?,
                purpose = ?,
                repurchase_purpose = ?,
                repurchase_remark = ?,
                share_type = ?,
                latest_price = ?,
                price_change = ?,
                eastmoney_url = ?,
                raw_data = ?,
                updated_at = ?
            WHERE unique_key = ?
        ''', (
            data.get('stock_name'),
            data.get('status'),
            data.get('status_raw'),
            data.get('implementation_status'),
            data.get('progress'),
            data.get('plan_amount_high'),
            data.get('plan_amount_low'),
            data.get('plan_amount_min'),
            data.get('plan_amount_max'),
            data.get('plan_shares_min'),
            data.get('plan_shares_max'),
            data.get('plan_price_lower'),
            data.get('plan_price_upper'),
            data.get('repurchase_amount'),
            data.get('repurchase_quantity'),
            data.get('actual_amount'),
            data.get('actual_shares'),
            data.get('avg_price'),
            data.get('actual_price_min'),
            data.get('actual_price_max'),
            data.get('repurchase_price_high'),
            data.get('repurchase_price_low'),
            data.get('finish_date'),
            data.get('update_date'),
            data.get('start_date'),
            data.get('repurchase_end_date'),
            data.get('purpose'),
            data.get('repurchase_purpose'),
            data.get('repurchase_remark'),
            data.get('share_type'),
            data.get('latest_price'),
            data.get('price_change'),
            data.get('eastmoney_url'),
            json.dumps(data.get('raw_data', {}), ensure_ascii=False),
            now,
            unique_key
        ))
        action = 'updated'
    else:
        cursor.execute('''
            INSERT INTO repurchase_plans (
                unique_key, stock_code, stock_name, dim_date, status, status_raw,
                implementation_status, progress,
                plan_amount_high, plan_amount_low, plan_amount_min, plan_amount_max,
                plan_shares_min, plan_shares_max, plan_price_lower, plan_price_upper,
                repurchase_amount, repurchase_quantity, actual_amount, actual_shares,
                avg_price, actual_price_min, actual_price_max,
                repurchase_price_high, repurchase_price_low,
                finish_date, update_date, start_date, repurchase_end_date,
                purpose, repurchase_purpose, repurchase_remark, share_type,
                latest_price, price_change, eastmoney_url,
                raw_data, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            unique_key,
            data.get('stock_code'),
            data.get('stock_name'),
            data.get('dim_date'),
            data.get('status'),
            data.get('status_raw'),
            data.get('implementation_status'),
            data.get('progress'),
            data.get('plan_amount_high'),
            data.get('plan_amount_low'),
            data.get('plan_amount_min'),
            data.get('plan_amount_max'),
            data.get('plan_shares_min'),
            data.get('plan_shares_max'),
            data.get('plan_price_lower'),
            data.get('plan_price_upper'),
            data.get('repurchase_amount'),
            data.get('repurchase_quantity'),
            data.get('actual_amount'),
            data.get('actual_shares'),
            data.get('avg_price'),
            data.get('actual_price_min'),
            data.get('actual_price_max'),
            data.get('repurchase_price_high'),
            data.get('repurchase_price_low'),
            data.get('finish_date'),
            data.get('update_date'),
            data.get('start_date'),
            data.get('repurchase_end_date'),
            data.get('purpose'),
            data.get('repurchase_purpose'),
            data.get('repurchase_remark'),
            data.get('share_type'),
            data.get('latest_price'),
            data.get('price_change'),
            data.get('eastmoney_url'),
            json.dumps(data.get('raw_data', {}), ensure_ascii=False),
            now,
            now
        ))
        action = 'inserted'
    
    conn.commit()
    conn.close()
    return action


def update_cancel_fields(stock_code, dim_date, plan_amount_high, cancel_data: dict):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    unique_key = generate_unique_key(stock_code, dim_date, plan_amount_high)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute('''
        UPDATE repurchase_plans SET
            cancel_quantity = ?,
            cancel_ratio = ?,
            cancel_amount = ?,
            cancel_price = ?,
            cancel_date = ?,
            cancel_after_total = ?,
            cninfo_pdf_url = ?,
            cninfo_pdf_parsed = 1,
            updated_at = ?
        WHERE unique_key = ?
    ''', (
        cancel_data.get('cancel_quantity'),
        cancel_data.get('cancel_ratio'),
        cancel_data.get('cancel_amount'),
        cancel_data.get('cancel_price'),
        cancel_data.get('cancel_date'),
        cancel_data.get('cancel_after_total'),
        cancel_data.get('cninfo_pdf_url'),
        now,
        unique_key
    ))
    
    conn.commit()
    conn.close()


def update_pdf_url_only(stock_code, dim_date, plan_amount_high, pdf_url: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    unique_key = generate_unique_key(stock_code, dim_date, plan_amount_high)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute('''
        UPDATE repurchase_plans SET
            cninfo_pdf_url = ?,
            updated_at = ?
        WHERE unique_key = ?
    ''', (pdf_url, now, unique_key))
    
    conn.commit()
    conn.close()


def update_return_data(unique_key: str, return_data: dict):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute('''
        UPDATE repurchase_plans SET
            return_5_stock = ?,
            return_5_index = ?,
            return_5_excess = ?,
            return_10_stock = ?,
            return_10_index = ?,
            return_10_excess = ?,
            return_20_stock = ?,
            return_20_index = ?,
            return_20_excess = ?,
            return_30_stock = ?,
            return_30_index = ?,
            return_30_excess = ?,
            updated_at = ?
        WHERE unique_key = ?
    ''', (
        return_data.get('return_5_stock'),
        return_data.get('return_5_index'),
        return_data.get('return_5_excess'),
        return_data.get('return_10_stock'),
        return_data.get('return_10_index'),
        return_data.get('return_10_excess'),
        return_data.get('return_20_stock'),
        return_data.get('return_20_index'),
        return_data.get('return_20_excess'),
        return_data.get('return_30_stock'),
        return_data.get('return_30_index'),
        return_data.get('return_30_excess'),
        now,
        unique_key
    ))
    
    conn.commit()
    conn.close()


def get_all_plans() -> list:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT * FROM repurchase_plans 
        WHERE id IN (
            SELECT id FROM (
                SELECT id, 
                       ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                           COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                       ) as rn
                FROM repurchase_plans
            ) WHERE rn = 1
        )
        ORDER BY update_date DESC
    ''')
    rows = cursor.fetchall()
    
    result = []
    for row in rows:
        item = dict(row)
        if item.get('raw_data'):
            item['raw_data'] = json.loads(item['raw_data'])
        result.append(item)
    
    conn.close()
    return result


def get_plans_by_status(status: str) -> list:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT * FROM repurchase_plans 
        WHERE status = ? AND id IN (
            SELECT id FROM (
                SELECT id, 
                       ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                           COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                       ) as rn
                FROM repurchase_plans WHERE status = ?
            ) WHERE rn = 1
        )
        ORDER BY update_date DESC
    ''', (status, status))
    rows = cursor.fetchall()
    
    result = []
    for row in rows:
        item = dict(row)
        if item.get('raw_data'):
            item['raw_data'] = json.loads(item['raw_data'])
        result.append(item)
    
    conn.close()
    return result


def get_plans_by_date_range(start_date: str, end_date: str, status: str = None) -> list:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if status == 'completed':
        cursor.execute('''
            SELECT * FROM repurchase_plans 
            WHERE id IN (
                SELECT id FROM (
                    SELECT id, 
                           ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                               COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                           ) as rn
                    FROM repurchase_plans 
                    WHERE status = ? AND update_date >= ? AND update_date <= ?
                ) WHERE rn = 1
            )
            ORDER BY update_date DESC
        ''', (status, start_date, end_date))
    elif status:
        cursor.execute('''
            SELECT * FROM repurchase_plans 
            WHERE id IN (
                SELECT id FROM (
                    SELECT id, 
                           ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                               COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                           ) as rn
                    FROM repurchase_plans 
                    WHERE status = ? AND update_date >= ? AND update_date <= ?
                ) WHERE rn = 1
            )
            ORDER BY update_date DESC
        ''', (status, start_date, end_date))
    else:
        cursor.execute('''
            SELECT * FROM repurchase_plans 
            WHERE id IN (
                SELECT id FROM (
                    SELECT id, 
                           ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                               COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                           ) as rn
                    FROM repurchase_plans 
                    WHERE update_date >= ? AND update_date <= ?
                ) WHERE rn = 1
            )
            ORDER BY update_date DESC
        ''', (start_date, end_date))
    
    rows = cursor.fetchall()
    
    result = []
    for row in rows:
        item = dict(row)
        if item.get('raw_data'):
            item['raw_data'] = json.loads(item['raw_data'])
        result.append(item)
    
    conn.close()
    return result


def search_plans(keyword: str) -> list:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT * FROM repurchase_plans 
        WHERE (stock_code LIKE ? OR stock_name LIKE ?)
        AND id IN (
            SELECT id FROM (
                SELECT id, 
                       ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                           COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                       ) as rn
                FROM repurchase_plans
            ) WHERE rn = 1
        )
        ORDER BY update_date DESC
    ''', (f'%{keyword}%', f'%{keyword}%'))
    
    rows = cursor.fetchall()
    
    result = []
    for row in rows:
        item = dict(row)
        if item.get('raw_data'):
            item['raw_data'] = json.loads(item['raw_data'])
        result.append(item)
    
    conn.close()
    return result


def get_unparsed_pdfs() -> list:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT unique_key, stock_code, stock_name, dim_date, plan_amount_high, cninfo_pdf_url 
        FROM repurchase_plans 
        WHERE cninfo_pdf_parsed = 0 AND cninfo_pdf_url IS NOT NULL
    ''')
    
    rows = cursor.fetchall()
    result = [dict(row) for row in rows]
    
    conn.close()
    return result


def log_update(records_fetched: int, records_added: int, records_updated: int, status: str = 'success'):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute('''
        INSERT INTO update_log (update_time, records_fetched, records_added, records_updated, status)
        VALUES (?, ?, ?, ?, ?)
    ''', (now, records_fetched, records_added, records_updated, status))
    
    conn.commit()
    conn.close()


def get_last_update_time() -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('SELECT MAX(update_time) as last_update FROM update_log WHERE status = "success"')
    row = cursor.fetchone()
    
    conn.close()
    return row['last_update'] if row and row['last_update'] else None


def get_stats() -> dict:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT COUNT(*) as total FROM (
            SELECT stock_code FROM (
                SELECT stock_code, 
                       ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                           COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                       ) as rn
                FROM repurchase_plans
            ) WHERE rn = 1
        )
    ''')
    total = cursor.fetchone()['total']
    
    cursor.execute('''
        SELECT status, COUNT(*) as count FROM (
            SELECT status, stock_code FROM (
                SELECT status, stock_code, 
                       ROW_NUMBER() OVER (PARTITION BY stock_code ORDER BY 
                           COALESCE(NULLIF(update_date, ''), NULLIF(dim_date, '')) DESC
                       ) as rn
                FROM repurchase_plans
            ) WHERE rn = 1
        ) GROUP BY status
    ''')
    status_counts = {row['status']: row['count'] for row in cursor.fetchall()}
    
    cursor.execute('SELECT COUNT(*) as parsed FROM repurchase_plans WHERE cninfo_pdf_parsed = 1')
    parsed = cursor.fetchone()['parsed']
    
    cursor.execute('SELECT COUNT(*) as unparsed FROM repurchase_plans WHERE cninfo_pdf_parsed = 0 AND cninfo_pdf_url IS NOT NULL')
    unparsed = cursor.fetchone()['unparsed']
    
    conn.close()
    
    return {
        'total': total,
        'completed': status_counts.get('completed', 0),
        'ongoing': status_counts.get('ongoing', 0),
        'pending': status_counts.get('pending', 0),
        'pdf_parsed': parsed,
        'pdf_unparsed': unparsed
    }


def get_return_summary(start_date: str = None, end_date: str = None) -> dict:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    where_clause = "WHERE status = 'completed'"
    params = []
    
    if start_date and end_date:
        where_clause += " AND update_date >= ? AND update_date <= ?"
        params = [start_date, end_date]
    elif start_date:
        where_clause += " AND update_date >= ?"
        params = [start_date]
    elif end_date:
        where_clause += " AND update_date <= ?"
        params = [end_date]
    
    cursor.execute(f'''
        SELECT 
            COUNT(*) as total_count,
            AVG(return_5_stock) as avg_5_stock,
            AVG(return_5_excess) as avg_5_excess,
            AVG(return_10_stock) as avg_10_stock,
            AVG(return_10_excess) as avg_10_excess,
            AVG(return_20_stock) as avg_20_stock,
            AVG(return_20_excess) as avg_20_excess,
            AVG(return_30_stock) as avg_30_stock,
            AVG(return_30_excess) as avg_30_excess
        FROM repurchase_plans 
        {where_clause}
    ''', params)
    
    row = cursor.fetchone()
    
    conn.close()
    
    def safe_avg(val):
        if val is None:
            return None
        return round(val, 2)
    
    return {
        'total_count': row['total_count'] if row else 0,
        'avg_5_stock': safe_avg(row['avg_5_stock']) if row else None,
        'avg_5_excess': safe_avg(row['avg_5_excess']) if row else None,
        'avg_10_stock': safe_avg(row['avg_10_stock']) if row else None,
        'avg_10_excess': safe_avg(row['avg_10_excess']) if row else None,
        'avg_20_stock': safe_avg(row['avg_20_stock']) if row else None,
        'avg_20_excess': safe_avg(row['avg_20_excess']) if row else None,
        'avg_30_stock': safe_avg(row['avg_30_stock']) if row else None,
        'avg_30_excess': safe_avg(row['avg_30_excess']) if row else None,
    }


def get_uncalculated_returns() -> list:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT unique_key, stock_code, stock_name, finish_date 
        FROM repurchase_plans 
        WHERE status = 'completed' 
        AND finish_date IS NOT NULL 
        AND finish_date != ''
        AND return_5_stock IS NULL
        ORDER BY finish_date DESC
    ''')
    
    rows = cursor.fetchall()
    result = [dict(row) for row in rows]
    
    conn.close()
    return result


def batch_update_returns(returns_list: list) -> int:
    if not returns_list:
        return 0
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    updated = 0
    
    for item in returns_list:
        try:
            cursor.execute('''
                UPDATE repurchase_plans SET
                    return_5_stock = ?,
                    return_5_index = ?,
                    return_5_excess = ?,
                    return_10_stock = ?,
                    return_10_index = ?,
                    return_10_excess = ?,
                    return_20_stock = ?,
                    return_20_index = ?,
                    return_20_excess = ?,
                    return_30_stock = ?,
                    return_30_index = ?,
                    return_30_excess = ?,
                    updated_at = ?
                WHERE unique_key = ?
            ''', (
                item.get('return_5_stock'),
                item.get('return_5_index'),
                item.get('return_5_excess'),
                item.get('return_10_stock'),
                item.get('return_10_index'),
                item.get('return_10_excess'),
                item.get('return_20_stock'),
                item.get('return_20_index'),
                item.get('return_20_excess'),
                item.get('return_30_stock'),
                item.get('return_30_index'),
                item.get('return_30_excess'),
                now,
                item.get('unique_key')
            ))
            updated += 1
        except Exception as e:
            print(f"更新失败 {item.get('stock_code')}: {e}")
    
    conn.commit()
    conn.close()
    
    return updated


if __name__ == '__main__':
    init_database()
    print("数据库初始化完成")
    print(get_stats())
