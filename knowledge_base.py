import pandas as pd
import sqlite3
import os
import re # Import regex to clean weird characters

def excel_to_sqlite(file_path, db_name="knowledge_base.db"):
    filename = os.path.basename(file_path)
    # 1. Clean Table Name
    table_name = os.path.splitext(filename)[0]
    table_name = re.sub(r'[^a-zA-Z0-9_]', '_', table_name) # Replace any non-alphanumeric char with _
    
    try:
        # 2. Load Data
        if file_path.endswith('.csv'):
            df = pd.read_csv(file_path)
        elif file_path.endswith(('.xls', '.xlsx')):
            df = pd.read_excel(file_path)
        else:
            return None, f"Error: Unsupported file format for {filename}"
        
        # 3. AGGRESSIVE COLUMN CLEANING
        new_columns = []
        for col in df.columns:
            # Convert to string
            c = str(col).strip()
            # Replace / with _ (Fixes "State/Country" -> "State_Country")
            c = c.replace("/", "_").replace("\\", "_").replace(" ", "_")
            # Remove parentheses like "(Year)" -> "Year"
            c = c.replace("(", "").replace(")", "")
            new_columns.append(c)
            
        df.columns = new_columns
        
        # 4. Save to SQLite
        conn = sqlite3.connect(db_name)
        df.to_sql(table_name, conn, if_exists='replace', index=False)
        
        # 5. Extract Schema
        cursor = conn.cursor()
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [col[1] for col in cursor.fetchall()]
        conn.close()
        
        # Schema for AI
        schema_string = f"Table: {table_name}, Columns: [{', '.join(columns)}]"
        return schema_string, None

    except Exception as e:
        return None, f"Error processing file: {str(e)}"