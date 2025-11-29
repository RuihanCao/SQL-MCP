import pandas as pd
import sqlite3
import os
import re

def excel_to_sqlite(file_path, db_name="knowledge_base.db"):
    filename = os.path.basename(file_path)
    # 1. Clean Table Name
    table_name = os.path.splitext(filename)[0]
    table_name = re.sub(r'[^a-zA-Z0-9_]', '_', table_name)
    
    try:
        # 2. Load Data
        if file_path.endswith('.csv'):
            df = pd.read_csv(file_path)
        elif file_path.endswith(('.xls', '.xlsx')):
            df = pd.read_excel(file_path)
        else:
            return None, f"Error: Unsupported file format for {filename}"
        
        # 3. AGGRESSIVE COLUMN CLEANING (Crucial for reliability)
        new_columns = []
        for col in df.columns:
            c = str(col).strip()
            # Replace special chars with underscores
            c = c.replace("/", "_").replace("\\", "_").replace(" ", "_").replace("-", "_")
            # Remove purely aesthetic symbols
            c = c.replace("(", "").replace(")", "").replace("?", "").replace(".", "")
            new_columns.append(c)
            
        df.columns = new_columns
        
        # 4. Save to SQLite
        conn = sqlite3.connect(db_name)
        df.to_sql(table_name, conn, if_exists='replace', index=False)
        
        # 5. Extract Schema in "CREATE TABLE" Format (Best for Qwen/BIRD)
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({table_name})")
        schema_info = cursor.fetchall()
        
        # Build standard SQL Create statement
        # format: col_name data_type
        col_defs = []
        for col in schema_info:
            col_name = col[1]
            col_type = col[2] 
            col_defs.append(f"    {col_name} {col_type}")
            
        schema_string = f"CREATE TABLE {table_name} (\n" + ",\n".join(col_defs) + "\n);"
        
        conn.close()
        return schema_string, None

    except Exception as e:
        return None, f"Error processing file: {str(e)}"