import os
import sys
import json
import time
import threading
import asyncio
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pandas as pd

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import FastOCRRecognizer

app = FastAPI(title="东航自动化系统", version="1.0.0")

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局状态管理
class GlobalState:
    def __init__(self):
        self.accounts = []
        self.configs = []
        self.matched_tasks = []
        self.is_running = False
        self.results = []
        self.logs = []
        self.target_time = "00:22:00"
        self.fill_form_time = "00:00:15"
        self.click_offset_interval = 100
        self.threads = []

state = GlobalState()

# 数据模型
class Config(BaseModel):
    configId: str
    passenger_count: int
    dep_city_1: str
    arr_city_1: str
    dep_date_1: str
    flight_no_1: str
    dep_city_2: str
    arr_city_2: str
    dep_date_2: str
    flight_no_2: str
    team_name: str
    contact_person: str
    contact_phone: str

class Account(BaseModel):
    configId: str
    username: str
    password: str

class TimeSettings(BaseModel):
    target_time: str
    fill_form_time: str

# 辅助函数
def read_configs_from_json(file_path):
    required_fields = [
        "configId", "passenger_count", "dep_city_1", "arr_city_1",
        "dep_date_1", "flight_no_1", "dep_city_2", "arr_city_2",
        "dep_date_2", "flight_no_2", "team_name", "contact_person", "contact_phone"
    ]
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            configs = json.load(f)
        if not isinstance(configs, list):
            # 尝试将单个配置转换为列表
            configs = [configs]
        valid_configs = []
        for config in configs:
            missing_fields = [field for field in required_fields if field not in config]
            if not missing_fields:
                valid_configs.append(config)
            else:
                # 记录无效配置，但不抛出异常
                add_log(f"配置 {config.get('configId', '未知')} 缺少字段: {', '.join(missing_fields)}")
        return valid_configs
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"配置文件格式错误，不是有效的JSON格式: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取配置文件失败: {str(e)}")

def read_accounts_from_excel(file_path):
    # 支持的列名映射，提高灵活性
    column_mapping = {
        "configId": ["configid", "配置id", "配置id", "配置id"],
        "username": ["username", "账号", "用户名", "user"],
        "password": ["password", "密码", "pwd"]
    }
    
    try:
        df = pd.read_excel(file_path)
        
        # 转换列名为小写，方便匹配
        df.columns = [col.lower() for col in df.columns]
        
        # 检查并映射列名
        mapped_columns = {}
        for required_col, aliases in column_mapping.items():
            found = False
            for alias in aliases:
                if alias.lower() in df.columns:
                    mapped_columns[required_col] = alias.lower()
                    found = True
                    break
            if not found:
                # 提供更友好的错误信息
                raise ValueError(f"账号文件缺失列: {required_col}，支持的列名: {', '.join(aliases)}")
        
        accounts = []
        seen_config_ids = set()
        for _, row in df.iterrows():
            config_id = str(row[mapped_columns["configId"]]).strip()
            username = str(row[mapped_columns["username"]]).strip()
            password = str(row[mapped_columns["password"]]).strip()
            if config_id and username and password and config_id not in seen_config_ids:
                seen_config_ids.add(config_id)
                accounts.append({
                    "configId": config_id,
                    "username": username,
                    "password": password
                })
        return accounts
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"读取账号文件失败: {str(e)}")

def match_accounts_with_configs(accounts, configs):
    config_map = {config["configId"]: config for config in configs}
    matched = []
    for account in accounts:
        config_id = account["configId"]
        if config_id in config_map:
            matched.append({
                "username": account["username"],
                "password": account["password"],
                "config": config_map[config_id]
            })
            del config_map[config_id]
    return matched

# 重定向print输出到日志
import sys

class PrintLogger:
    def __init__(self):
        self.original_stdout = sys.stdout
        self.buffer = []
    
    def write(self, message):
        # 输出到原始stdout
        self.original_stdout.write(message)
        
        # 处理消息，保留完整内容
        line = message.strip()
        if not line:
            return
        
        # 先移除ANSI颜色代码，但保留原始内容结构
        import re
        line = re.sub(r'\x1b\[[0-9;]*m', '', line)
        
        # 不过滤任何日志，确保所有日志都能被捕获
        # 只过滤掉空行
        if line:
            state.logs.append(line)
            # 限制日志数量
            if len(state.logs) > 1000:
                state.logs = state.logs[-1000:]
    
    def flush(self):
        self.original_stdout.flush()
    
    def isatty(self):
        # 实现isatty方法，返回原始stdout的isatty结果
        return self.original_stdout.isatty()
    
    def fileno(self):
        # 实现fileno方法，返回原始stdout的文件描述符
        return self.original_stdout.fileno()

# 初始化日志记录器
print_logger = PrintLogger()
sys.stdout = print_logger
# 同时重定向stderr
sys.stderr = print_logger

def add_log(message):
    """直接添加日志条目，保持与主程序输出格式一致"""
    # 直接添加到日志，不添加额外时间戳（主程序已经包含）
    if message:
        state.logs.append(message)
        # 限制日志数量
        if len(state.logs) > 1000:
            state.logs = state.logs[-1000:]
    return message

def run_single_account(task, fill_form_time, click_offset=0):
    username = task["username"]
    password = task["password"]
    config = task["config"]
    result = {
        "username": username,
        "success": False,
        "config": config,
        "submit_time": None,
        "message": "初始化失败"
    }

    # 检查是否已停止
    if not state.is_running:
        result["message"] = "任务已被停止"
        add_log(f"[{username}] 任务已被停止")
        return result

    try:
        add_log(f"启动账号任务（configId: {config['configId']}，错峰偏移: {click_offset}ms）")
        
        # 检查是否已停止
        if not state.is_running:
            result["message"] = "任务已被停止"
            add_log(f"[{username}] 任务已被停止")
            return result
            
        # 将is_running状态传递给FastOCRRecognizer
        recognizer = FastOCRRecognizer(username, password, config, fill_form_time, click_offset)
        recognizer.is_running = lambda: state.is_running
        
        # 检查是否已停止
        if not state.is_running:
            result["message"] = "任务已被停止"
            add_log(f"[{username}] 任务已被停止")
            return result
            
        # 设置超时机制，防止任务无限执行
        import threading
        import time
        
        # 定义超时处理函数
        def timeout_handler():
            nonlocal result
            if state.is_running:
                # 如果任务仍在运行，强制停止
                state.is_running = False
                result["message"] = "任务执行超时，已被强制停止"
                add_log(f"[{username}] 任务执行超时，已被强制停止")
                # 尝试关闭浏览器
                try:
                    if hasattr(recognizer, 'driver') and recognizer.driver:
                        recognizer.driver.quit()
                        add_log(f"[{username}] 浏览器已强制关闭")
                except:
                    pass
        
        # 设置300秒超时
        timeout_thread = threading.Timer(300, timeout_handler)
        timeout_thread.daemon = True
        timeout_thread.start()
        
        try:
            submit_time = recognizer.main_login_process()
        finally:
            # 取消超时计时器
            timeout_thread.cancel()

        # 检查是否已停止
        if not state.is_running:
            result["message"] = "任务已被停止"
            add_log(f"[{username}] 任务已被停止")
            # 尝试关闭浏览器
            try:
                if hasattr(recognizer, 'driver') and recognizer.driver:
                    recognizer.driver.quit()
                    add_log(f"[{username}] 浏览器已关闭")
            except:
                pass
            return result

        if isinstance(submit_time, str) and len(submit_time) >= 10:
            result["success"] = True
            result["submit_time"] = submit_time
            result["message"] = f"订单提交成功（时间: {submit_time}）"
            add_log(f"[{username}] 任务执行成功")
        else:
            result["message"] = "执行失败（未获取到有效提交时间）"
            add_log(f"[{username}] 任务执行失败")

        return result

    except Exception as e:
        # 检查是否已停止，避免在停止后记录异常日志
        if state.is_running:
            error_msg = f"任务异常: {str(e)}"
            result["message"] = error_msg
            add_log(f"[{username}] {error_msg}")
        else:
            result["message"] = "任务已被停止"
            add_log(f"[{username}] 任务已被停止")
        # 尝试关闭浏览器
        try:
            if 'recognizer' in locals() and hasattr(recognizer, 'driver') and recognizer.driver:
                recognizer.driver.quit()
                add_log(f"[{username}] 浏览器已关闭")
        except:
            pass
        return result

# API路由
@app.get("/api/status")
def get_status():
    return {
        "is_running": state.is_running,
        "accounts_count": len(state.accounts),
        "configs_count": len(state.configs),
        "matched_tasks_count": len(state.matched_tasks),
        "results_count": len(state.results),
        "target_time": state.target_time,
        "fill_form_time": state.fill_form_time
    }

@app.get("/api/logs")
def get_logs():
    return {"logs": state.logs}

@app.post("/api/logs/clear")
def clear_logs():
    state.logs.clear()
    add_log("日志已清空")
    return {"message": "日志已清空"}

@app.get("/api/results")
def get_results():
    return {"results": state.results}

@app.post("/api/results/clear")
def clear_results():
    state.results.clear()
    add_log("结果已清空")
    return {"message": "结果已清空"}

# 账号管理
@app.get("/api/accounts")
def get_accounts():
    return {"accounts": state.accounts}

@app.post("/api/accounts/upload")
async def upload_accounts(file: UploadFile = File(...)):
    if not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="只支持Excel文件")
    
    file_path = f"temp_accounts_{datetime.now().timestamp()}.xlsx"
    try:
        with open(file_path, "wb") as f:
            f.write(await file.read())
        accounts = read_accounts_from_excel(file_path)
        state.accounts = accounts
        add_log(f"成功上传{len(accounts)}个账号")
        # 自动匹配
        state.matched_tasks = match_accounts_with_configs(state.accounts, state.configs)
        add_log(f"自动匹配{len(state.matched_tasks)}组账号与配置")
        return {"message": f"成功上传{len(accounts)}个账号", "accounts": accounts}
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

@app.post("/api/accounts/add")
def add_account(account: Account):
    state.accounts.append(account.dict())
    # 自动匹配
    state.matched_tasks = match_accounts_with_configs(state.accounts, state.configs)
    add_log(f"手动添加账号: {account.username}")
    return {"message": "账号添加成功", "accounts": state.accounts}

@app.post("/api/accounts/clear")
def clear_accounts():
    state.accounts.clear()
    state.matched_tasks.clear()
    add_log("账号已清空")
    return {"message": "账号已清空"}

# 行程信息管理
@app.get("/api/configs")
def get_configs():
    return {"configs": state.configs}

@app.post("/api/configs/upload")
async def upload_configs(file: UploadFile = File(...)):
    if not file.filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="只支持JSON文件")
    
    file_path = f"temp_configs_{datetime.now().timestamp()}.json"
    try:
        with open(file_path, "wb") as f:
            f.write(await file.read())
        configs = read_configs_from_json(file_path)
        state.configs = configs
        add_log(f"成功上传{len(configs)}个行程配置")
        # 自动匹配
        state.matched_tasks = match_accounts_with_configs(state.accounts, state.configs)
        add_log(f"自动匹配{len(state.matched_tasks)}组账号与配置")
        return {"message": f"成功上传{len(configs)}个行程配置", "configs": configs}
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

@app.post("/api/configs/add")
def add_config(config: Config):
    state.configs.append(config.dict())
    # 自动匹配
    state.matched_tasks = match_accounts_with_configs(state.accounts, state.configs)
    add_log(f"手动添加行程配置: {config.configId}")
    return {"message": "行程配置添加成功", "configs": state.configs}

@app.post("/api/configs/clear")
def clear_configs():
    state.configs.clear()
    state.matched_tasks.clear()
    add_log("行程配置已清空")
    return {"message": "行程配置已清空"}

# 时间设置
@app.get("/api/time-settings")
def get_time_settings():
    return {
        "target_time": state.target_time,
        "fill_form_time": state.fill_form_time,
        "click_offset_interval": state.click_offset_interval
    }

@app.post("/api/time-settings")
def set_time_settings(settings: TimeSettings):
    state.target_time = settings.target_time
    state.fill_form_time = settings.fill_form_time
    add_log(f"时间设置已更新: 目标时间={settings.target_time}, 填表时间={settings.fill_form_time}")
    return {"message": "时间设置已更新", "settings": settings.dict()}

# 运行控制
@app.post("/api/run")
def run_tasks():
    if state.is_running:
        raise HTTPException(status_code=400, detail="系统正在运行中")
    
    if not state.matched_tasks:
        raise HTTPException(status_code=400, detail="没有匹配的账号和配置")
    
    state.is_running = True
    state.results.clear()
    state.threads.clear()
    add_log("开始执行任务")
    
    def task_executor():
        try:
            # 等待目标时间，同时检查是否需要停止
            while True:
                if not state.is_running:
                    add_log("任务已被停止")
                    return
                
                current_time = datetime.now().strftime("%H:%M:%S")
                if current_time >= state.target_time:
                    add_log(f"整体任务时间到达 {current_time}，开始初始化任务！")
                    break
                time.sleep(0.1)
            
            # 执行任务前再次检查
            if not state.is_running:
                add_log("任务已被停止")
                return
            
            # 执行任务
            results = []
            threads = []
            results_lock = threading.Lock()
            
            def thread_callback(task_result):
                with results_lock:
                    results.append(task_result)
                    state.results.append(task_result)
            
            for idx, task in enumerate(state.matched_tasks):
                # 每次启动线程前检查是否需要停止
                if not state.is_running:
                    add_log("任务已被停止，停止启动新线程")
                    break
                
                click_offset = (idx + 1) * state.click_offset_interval
                thread = threading.Thread(
                    target=lambda t, f, o: thread_callback(run_single_account(t, f, o)),
                    args=(task, state.fill_form_time, click_offset)
                )
                threads.append(thread)
                thread.start()
            
            state.threads = threads
            
            # 等待所有线程完成
            for thread in threads:
                thread.join()
            
            if state.is_running:
                add_log(f"所有任务处理完毕，共{len(results)}个任务")
        except Exception as e:
            add_log(f"任务执行异常: {str(e)}")
        finally:
            state.is_running = False
    
    threading.Thread(target=task_executor, daemon=True).start()
    return {"message": "任务已启动"}

@app.post("/api/stop")
def stop_tasks():
    # 设置停止标志
    state.is_running = False
    
    # 记录终止任务日志
    add_log("终止任务请求已接收，正在停止所有任务...")
    
    # 清空所有任务和结果
    state.matched_tasks.clear()
    state.results.clear()
    
    # 停止所有线程（注意：Python中无法直接终止线程，但可以通过设置标志让线程自行退出）
    add_log("任务已停止")
    
    # 添加更强制的停止逻辑
    # 1. 停止所有正在运行的线程
    for thread in state.threads:
        if thread.is_alive():
            # Python中无法直接终止线程，但可以通过设置标志让线程自行退出
            add_log(f"线程 {thread.name} 正在停止...")
    
    # 2. 强制终止程序（这会结束整个Python进程）
    add_log("正在强制终止程序...")
    add_log("所有自动化进程已完全终止")
    
    # 强制退出程序
    import os
    import sys
    os._exit(0)
    return {"message": "任务已完全停止"}

# WebSocket路由
@app.websocket("/ws/logs")
async def websocket_logs(websocket: WebSocket):
    await websocket.accept()
    # 发送现有日志
    for log in state.logs:
        await websocket.send_json({"log": log})
    
    # 持续发送新日志
    last_log_count = len(state.logs)
    try:
        while True:
            if len(state.logs) > last_log_count:
                new_logs = state.logs[last_log_count:]
                for log in new_logs:
                    await websocket.send_json({"log": log})
                last_log_count = len(state.logs)
            # 不等待接收消息，改为定期检查
            await asyncio.sleep(0.1)
    except Exception as e:
        print(f"WebSocket连接异常: {str(e)}")
        await websocket.close()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)