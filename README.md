# 东航自动化系统

一个基于Web的东航团队预订自动化系统，支持多账号管理、行程配置、定时执行和实时日志监控。

## 技术栈

### 后端
- Python 3.8+
- FastAPI - 高性能API框架
- Uvicorn - ASGI服务器
- Selenium - 浏览器自动化
- Pandas - 数据处理
- WebSockets - 实时日志推送

### 前端
- HTML5 + CSS3 + JavaScript
- Bootstrap 5 - 响应式UI框架
- Font Awesome - 图标库

## 功能特性

1. **账号管理**
   - 支持Excel文件批量导入账号
   - 支持手动添加单个账号
   - 支持清空历史账号信息

2. **行程信息管理**
   - 支持JSON文件批量导入行程配置
   - 支持手动添加单个行程
   - 支持清空历史行程信息

3. **运行控制**
   - 支持设置整体任务启动时间
   - 支持设置表单填写目标时间
   - 支持开始/停止运行控制

4. **日志系统**
   - 实时显示操作日志
   - 支持日志清空功能
   - 支持日志导出功能

5. **结果展示**
   - 清晰展示任务执行结果
   - 支持结果清空功能
   - 支持结果导出功能

6. **系统监控**
   - 实时显示系统运行状态
   - 显示账号、配置和匹配任务数量
   - 固定显示北京时间

## 项目结构

```
gimini/
├── backend/              # 后端代码
│   ├── app.py            # 主应用程序
│   ├── requirements.txt  # 依赖列表
│   └── start.bat         # Windows启动脚本
├── frontend/             # 前端代码
│   └── index.html        # 主页面
├── main.py               # 核心业务逻辑
├── configs.json          # 行程配置示例
├── 账号信息.xlsx          # 账号信息示例
├── chromedriver.exe      # Chrome驱动程序
└── README.md             # 项目说明文档
```

## 安装与部署

### 本地运行（Windows）

1. **安装Python 3.8+**
   - 从[Python官网](https://www.python.org/downloads/)下载并安装Python
   - 确保勾选"Add Python to PATH"

2. **启动后端服务**
   - 双击运行 `backend/start.bat` 文件
   - 或在命令行中执行：
     ```
     cd backend
     pip install -r requirements.txt
     python app.py
     ```

3. **访问前端页面**
   - 打开浏览器，访问 `http://localhost:8000/docs` 查看API文档
   - 访问 `frontend/index.html` 打开Web界面

### 服务器部署

1. **安装依赖**
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

2. **启动服务**
   ```bash
   uvicorn app:app --host 0.0.0.0 --port 8000
   ```

3. **配置Nginx（可选）**
   ```nginx
   server {
       listen 80;
       server_name your_domain.com;
       
       location / {
           root /path/to/gimini/frontend;
           index index.html;
       }
       
       location /api {
           proxy_pass http://localhost:8000;
           proxy_http_version 1.1;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection 'upgrade';
           proxy_set_header Host $host;
           proxy_cache_bypass $http_upgrade;
       }
       
       location /ws {
           proxy_pass http://localhost:8000;
           proxy_http_version 1.1;
           proxy_set_header Upgrade $http_upgrade;
           proxy_set_header Connection 'upgrade';
           proxy_set_header Host $host;
           proxy_cache_bypass $http_upgrade;
       }
   }
   ```

## 使用说明

### 1. 准备数据

- **账号信息**：准备Excel文件，包含`configId`、`账号`、`密码`列
- **行程配置**：准备JSON文件，格式参照`configs.json`示例

### 2. 登录系统

- 打开浏览器，访问 `frontend/index.html`
- 查看系统状态，确保系统已准备就绪

### 3. 导入数据

- 在"账号管理"页面上传账号Excel文件
- 在"行程管理"页面上传行程JSON文件
- 或手动添加账号和行程信息

### 4. 设置时间

- 在"运行控制"页面设置整体任务启动时间
- 设置表单填写目标时间

### 5. 启动运行

- 点击"开始运行"按钮启动任务
- 实时查看日志中心的运行日志
- 任务完成后在"结果展示"页面查看执行结果

### 6. 导出结果

- 在"日志中心"页面导出日志文件
- 在"结果展示"页面导出结果文件

## 配置说明

### configs.json 格式

```json
[
    {
        "configId": "config001",
        "passenger_count": 25,
        "dep_city_1": "PVG",
        "arr_city_1": "KMG",
        "dep_date_1": "2026-03-08",
        "flight_no_1": "MU5822",
        "dep_city_2": "KMG",
        "arr_city_2": "PVG",
        "dep_date_2": "2026-03-15",
        "flight_no_2": "MU5817",
        "team_name": "团队",
        "contact_person": "陈明",
        "contact_phone": 18087753868
    }
]
```

### 账号Excel格式

| configId | 账号 | 密码 |
|----------|------|------|
| config001 | test1 | password1 |
| config002 | test2 | password2 |

## 注意事项

1. 确保`chromedriver.exe`版本与本地Chrome浏览器版本匹配
2. 运行前请检查网络连接是否正常
3. 建议在非高峰时段运行系统
4. 定期清理日志和结果，避免占用过多磁盘空间
5. 系统运行过程中请勿关闭浏览器窗口

## 故障排除

### 1. 浏览器启动失败
   - 检查`chromedriver.exe`是否存在
   - 检查Chrome浏览器版本与驱动版本是否匹配
   - 确保Chrome浏览器已正确安装

### 2. 登录失败
   - 检查账号和密码是否正确
   - 检查网络连接是否正常
   - 检查验证码识别服务是否可用

### 3. 任务执行超时
   - 检查目标网站是否正常访问
   - 检查网络连接是否稳定
   - 考虑调整超时设置

### 4. 日志不显示
   - 检查WebSocket连接是否正常
   - 刷新页面重试
   - 检查浏览器控制台是否有错误信息

## 开发与扩展

### 添加新功能

1. 在`backend/app.py`中添加新的API路由
2. 在前端页面中添加相应的UI组件
3. 在`main.py`中扩展核心业务逻辑

### 自定义样式

- 修改`frontend/index.html`中的CSS样式
- 替换Bootstrap主题
- 自定义颜色方案

## 许可证

本项目仅供学习和研究使用，请勿用于商业用途。

## 联系方式

如有问题或建议，请联系项目维护人员。

---

**更新日期**：2025-11-28
**版本**：v1.0.0