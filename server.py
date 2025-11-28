import sys # <--- ADD THIS
from mcp.server.fastmcp import FastMCP
from llama_cpp import Llama
import sqlite3
import os
import knowledge_base

# Initialize Server
mcp = FastMCP("SQL_Knowledge_Base")

# Load Your Fine-Tuned Model
# Use 'r' for raw string to handle Windows backslashes correctly
MODEL_PATH = r"C:\Users\18052\Documents\MCP-Workspace\SQL-MCP\sql_model.gguf"

if not os.path.exists(MODEL_PATH):
    print(f"Error: Model not found at {MODEL_PATH}", file=sys.stderr)
    raise FileNotFoundError("Model file missing")

# --- CRITICAL FIX: Print to stderr so we don't break Cursor ---
print("Loading AI Model...", file=sys.stderr) 

try:
    llm = Llama(
        model_path=MODEL_PATH,
        n_ctx=2048,
        n_gpu_layers=0, # Keep at 0 for stability unless you tuned GPU setup
        verbose=False
    )
    print("✅ AI Model Loaded.", file=sys.stderr)
except Exception as e:
    print(f"Failed to load model: {e}", file=sys.stderr)
    raise e

def generate_sql_logic(schema, question):
    user_content = f"{schema}\nQuestion: {question}"
    
    # Use the chat template (Llama 3 style)
    response = llm.create_chat_completion(
        messages=[{"role": "user", "content": user_content}],
        max_tokens=200,
        stop=[";", "<|eot_id|>"], 
        temperature=0.1
    )
    
    raw_sql = response['choices'][0]['message']['content'].strip()
    if not raw_sql.endswith(";"):
        raw_sql += ";"
    return raw_sql

@mcp.tool()
def query_excel_file(file_path: str, user_question: str) -> str:
    """Analyzes an Excel/CSV file to answer a user's question."""
    
    # Log to stderr so you can debug in Cursor's output window later if needed
    print(f"Processing file: {file_path}", file=sys.stderr)

    if not os.path.exists(file_path):
        return f"Error: File not found at {file_path}"
    
    schema, error = knowledge_base.excel_to_sqlite(file_path)
    if error:
        return error
        
    print(f"Generating SQL for: {user_question}", file=sys.stderr)
    sql_query = generate_sql_logic(schema, user_question)
    print(f"Generated SQL: {sql_query}", file=sys.stderr)
    
    try:
        conn = sqlite3.connect("knowledge_base.db")
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        conn.close()
        
        if not results:
            return f"Query Used: {sql_query}\n\nQuery ran successfully but returned no data."
            
        return f"Query Used: {sql_query}\n\nResults found:\n{str(results)}"
        
    except Exception as e:
        return f"SQL Execution Error: {str(e)}\n\nBad Query: {sql_query}"

if __name__ == "__main__":
    mcp.run()