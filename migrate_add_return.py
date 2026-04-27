"""
数据库迁移脚本 - 添加收益字段
"""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "repurchase_data.db"

def migrate():
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    
    # 检查是否已添加新字段
    cursor.execute("PRAGMA table_info(repurchase_plans)")
    columns = [col[1] for col in cursor.fetchall()]
    
    new_columns = [
        ('return_5_stock', 'REAL'),
        ('return_5_index', 'REAL'),
        ('return_5_excess', 'REAL'),
        ('return_10_stock', 'REAL'),
        ('return_10_index', 'REAL'),
        ('return_10_excess', 'REAL'),
        ('return_20_stock', 'REAL'),
        ('return_20_index', 'REAL'),
        ('return_20_excess', 'REAL'),
        ('return_30_stock', 'REAL'),
        ('return_30_index', 'REAL'),
        ('return_30_excess', 'REAL'),
    ]
    
    for col_name, col_type in new_columns:
        if col_name not in columns:
            cursor.execute(f'ALTER TABLE repurchase_plans ADD COLUMN {col_name} {col_type}')
            print(f"添加字段: {col_name}")
    
    conn.commit()
    conn.close()
    print("迁移完成!")

if __name__ == '__main__':
    migrate()
