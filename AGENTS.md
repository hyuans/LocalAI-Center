# 平台与审核
- 按系统维护 macos/ 和 windows/，安装器、依赖与构建产物分开。公开仓库禁止提交模型、密钥和机器配置。
- 所有 AI 仅提交独立分支，不直接推送 main，不合并 PR，不启用自动合并。合并只由 hyuans 本人执行。
- 以下路径与命令均相对于 macos/。Windows 开发请先阅读 windows/README.md。

# 本地 AI 控制中心标准版
- 使用中文维护说明。先检查 git status，保留用户修改。两台 Mac 分支开发，提交前运行 ./manage.sh test。
- macOS 目录维护双引擎标准版。当前旧版多引擎工作目录不能直接用此版本覆盖。
- 界面 work/center/index.html，控制与聊天 work/center/server.py，菜单栏 App.swift，监控 work/monitor.html。
- work/engines/engine.py 管理启动参数，gateway.py 转发 API，numeric.py 提供监控数据，om_loader.py 接入 oMLX。
- 服务仅绑定 127.0.0.1，保持 8765 控制台、8097 OpenAI API、8098 监控、8112 mometal、8113 oMLX。默认输入 262144，额外预留 4096。保留 Origin、Host 与忙碌状态校验。
- 不提交个人路径、凭证、聊天、日志、模型、运行时、缓存或生成包。模型与应用分发包独立校验。不要在生产推理中自动切换或重启。
- 仅用 manage.sh deploy 发布工作目录内的控制台代码。Swift 启动器、引擎二进制、依赖与安装包的更新需独立构建并验证。
