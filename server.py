import sys
from mcp.server.fastmcp import FastMCP
from llama_cpp import Llama
import sqlite3
import os
import knowledge_base

# Initialize Server
mcp = FastMCP("SQL_Knowledge_Base")

# Configuration
# Make sure this matches the file name you downloaded!
MODEL_PATH = r"C:\Users\18052\Documents\MCP-Workspace\SQL-MCP\qwen2.5-coder-14b-instruct.Q4_K_M.gguf"

# 1. Load Model
if not os.path.exists(MODEL_PATH):
    print(f"❌ Error: Model not found at {MODEL_PATH}", file=sys.stderr)
    raise FileNotFoundError("Model file missing")

print("⏳ Loading Qwen 2.5 SQL Model...", file=sys.stderr)

try:
    llm = Llama(
        model_path=MODEL_PATH,
        n_ctx=2048,      # Matches your training context
        n_gpu_layers=-1, # -1 attempts to offload ALL layers to GPU (Best for speed)
        verbose=False
    )
    print("✅ AI Model Loaded Successfully.", file=sys.stderr)
except Exception as e:
    print(f"❌ Failed to load model: {e}", file=sys.stderr)
    raise e

def generate_sql_logic(schema, question):
    """
    Generates the prompt exactly as the model was trained.
    """
    user_content = f"""You are a SQL expert. Generate a SQL query to answer the question based on the database schema provided.

{schema}

Hint: Use the column names exactly as they appear in the schema.

Question: {question}"""
    
    # Qwen 2.5 Chat Template
    response = llm.create_chat_completion(
        messages=[
            {"role": "system", "content": "You are a helpful assistant."}, # Optional for Qwen, but safe
            {"role": "user", "content": user_content}
        ],
        max_tokens=256,
        # Critical: Qwen uses <|im_end|> to stop. We also stop at ; to be safe.
        stop=[";", "<|im_end|>", "<|endoftext|>"], 
        temperature=0.1
    )
    
    raw_sql = response['choices'][0]['message']['content'].strip()
    
    # Clean up any potential markdown formatting the model might add
    raw_sql = raw_sql.replace("```sql", "").replace("```", "").strip()
    
    if not raw_sql.endswith(";"):
        raw_sql += ";"
        
    return raw_sql

@mcp.tool()
def query_excel_file(file_path: str, user_question: str) -> str:
    """
    Reads an Excel/CSV file, converts it to a database, and answers a question using SQL.
    
    Args:
        file_path: Absolute path to the .xlsx or .csv file.
        user_question: The question to ask about the data (e.g. "Total revenue in 2023?")
    """
    
    print(f"📂 Processing file: {file_path}", file=sys.stderr)

    if not os.path.exists(file_path):
        return f"Error: File not found at {file_path}"
    
    # 1. Convert to SQLite & Get Schema
    schema, error = knowledge_base.excel_to_sqlite(file_path)
    if error:
        return error
        
    print(f"🧠 Generating SQL for: {user_question}", file=sys.stderr)
    
    # 2. Ask AI for SQL
    sql_query = generate_sql_logic(schema, user_question)
    print(f"💡 Generated SQL: {sql_query}", file=sys.stderr)
    
    # 3. Execute SQL
    try:
        conn = sqlite3.connect("knowledge_base.db")
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        columns = [description[0] for description in cursor.description]
        conn.close()
        
        if not results:
            return f"Query Used: {sql_query}\n\nQuery ran successfully but returned no data."
            
        # Format results nicely
        result_str = f"Query Used: {sql_query}\n\nResults:\n"
        result_str += f"Columns: {', '.join(columns)}\n"
        for row in results:
            result_str += f"{str(row)}\n"
            
        return result_str
        
    except Exception as e:
        return f"SQL Execution Error: {str(e)}\n\nBad Query: {sql_query}\n\nSchema Used:\n{schema}"

if __name__ == "__main__":
    mcp.run()