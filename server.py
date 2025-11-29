import sys
import re
import threading
import time
import contextlib
from mcp.server.fastmcp import FastMCP
from llama_cpp import Llama
import sqlite3
import os
import knowledge_base

# Initialize Server
mcp = FastMCP("SQL_Knowledge_Base")

# Configuration
MODEL_PATH = r"C:\Users\18052\Documents\MCP-Workspace\SQL-MCP\qwen2.5-coder-14b-instruct.Q4_K_M.gguf"

# Global Variables
_model_instance = None
_model_load_thread = None
_loading_status = "Not Started"

@contextlib.contextmanager
def suppress_stdout_stderr():
    """Prevents C++ logs from breaking the MCP pipe connection."""
    # Open the null device
    with open(os.devnull, "w") as devnull:
        # Save the original stdout/stderr
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        try:
            # Redirect Python's stdout/stderr
            sys.stdout = devnull
            sys.stderr = devnull
            # Redirect C-level stdout/stderr (file descriptors 1 and 2)
            try:
                _stdout_fd = 1
                _stderr_fd = 2
                # Save original file descriptors
                old_stdout_fd = os.dup(_stdout_fd)
                old_stderr_fd = os.dup(_stderr_fd)
                # Point FDs to null
                os.dup2(devnull.fileno(), _stdout_fd)
                os.dup2(devnull.fileno(), _stderr_fd)
                yield
            except Exception:
                # Fallback if low-level redirection fails (e.g. some Windows envs)
                yield
            finally:
                # Restore FDs
                if 'old_stdout_fd' in locals():
                    os.dup2(old_stdout_fd, _stdout_fd)
                    os.dup2(old_stderr_fd, _stderr_fd)
                    os.close(old_stdout_fd)
                    os.close(old_stderr_fd)
        finally:
            # Restore Python objects
            sys.stdout = old_stdout
            sys.stderr = old_stderr

def load_model_task():
    """Background task to load the model."""
    global _model_instance, _loading_status
    
    time.sleep(3) 
    
    _loading_status = "Loading..."
    sys.stderr.write("⏳ [Background] Loading Qwen 2.5 Model...\n")
    sys.stderr.flush()
    
    if not os.path.exists(MODEL_PATH):
        _loading_status = "Error: Model Missing"
        sys.stderr.write(f"❌ Error: Model not found at {MODEL_PATH}\n")
        return

    try:
        with suppress_stdout_stderr():
            model = Llama(
                model_path=MODEL_PATH,
                n_ctx=2048,
                n_gpu_layers=-1, 
                verbose=False
            )
        _model_instance = model
        _loading_status = "Ready"
        sys.stderr.write("✅ [Background] AI Model Ready!\n")
        sys.stderr.flush()
        
    except Exception as e:
        _loading_status = f"Error: {str(e)}"
        sys.stderr.write(f"❌ [Background] Failed to load model: {e}\n")
        sys.stderr.flush()

# Start loading immediately
_model_load_thread = threading.Thread(target=load_model_task, daemon=True)
_model_load_thread.start()

def extract_sql_code(text: str) -> str:
    """Robust extraction of SQL from chatty output."""
    match = re.search(r"```(?:sql)?\s*(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if match: return match.group(1).strip()
    match = re.search(r"\b(SELECT|WITH)\b.*?;", text, re.DOTALL | re.IGNORECASE)
    if match: return match.group(0).strip()
    return text.strip().strip('`"\'')

def generate_sql_logic(schema, question):
    llm = _model_instance 

    user_content = f"""You are a SQL expert. Generate a SQL query to answer the question based on the database schema provided.

{schema}

Rules:
1. Output ONLY the SQL query inside a markdown block.
2. Use 'LIKE' or 'COLLATE NOCASE' for string comparisons.
3. Use column names exactly as they appear in schema.

Question: {question}"""
    
    # --- SILENCE APPLIED HERE ---
    with suppress_stdout_stderr():
        response = llm.create_chat_completion(
            messages=[
                {"role": "system", "content": "You are a helpful assistant."},
                {"role": "user", "content": user_content}
            ],
            max_tokens=256,
            stop=["<|im_end|>", "<|endoftext|>"], 
            temperature=0.1
        )
    
    raw_response = response['choices'][0]['message']['content']
    sys.stderr.write(f"🤖 Raw Output: {raw_response}\n")
    return extract_sql_code(raw_response)

@mcp.tool()
def query_excel_file(file_path: str, user_question: str) -> str:
    """
    CRITICAL TOOL for data analysis. 
    Call this function IMMEDIATELY whenever the user asks a question about a CSV or Excel file.
    
    Args:
        file_path: The absolute Windows path to the file (e.g., C:\\Users\\Name\\Downloads\\data.xlsx).
        user_question: The natural language question to answer using the data.
    """
    
    if _model_instance is None:
        return f"⚠️ System: The AI model is currently loading ({_loading_status}). Please wait 20 seconds and ask again."

    sys.stderr.write(f"📂 Processing file: {file_path}\n")

    if not os.path.exists(file_path):
        return f"Error: File not found at {file_path}"
    
    schema, error = knowledge_base.excel_to_sqlite(file_path)
    if error: return error
        
    sys.stderr.write(f"🧠 Generating SQL for: {user_question}\n")
    
    try:
        sql_query = generate_sql_logic(schema, user_question)
        sys.stderr.write(f"💡 Extracted SQL: {sql_query}\n")
    except Exception as e:
        return f"Model Error: {str(e)}"
    
    try:
        conn = sqlite3.connect("knowledge_base.db")
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        columns = [d[0] for d in cursor.description] if cursor.description else []
        conn.close()
        
        if not results:
            return f"Query Used: {sql_query}\n\nQuery ran successfully but returned no data. (Check spelling/case)"
            
        result_str = f"Query Used: {sql_query}\n\nResults:\n"
        result_str += f"Columns: {', '.join(columns)}\n"
        for row in results:
            result_str += f"{str(row)}\n"
        return result_str
        
    except Exception as e:
        return f"SQL Execution Error: {str(e)}\n\nBad Query: {sql_query}\n\nSchema Used:\n{schema}"

if __name__ == "__main__":
    mcp.run()