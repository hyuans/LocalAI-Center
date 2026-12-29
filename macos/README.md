# 本地 AI 控制中心 · 标准版 1.0
适用于 M5 Pro。mometal 1.7.0 和 oMLX 0.8.9 共享 Qwen4 Unbound 4bit。此仓库维护控制代码，首次离线安装还需标准版 ZIP 和模型 TAR。安装器内固定的 SHA-256 对应首版资源。无需 Git 即可运行应用。

## 另一台 Mac 开发
装好 Git 后，在 bundle 所在目录执行以下命令。bundle 是快照，不能当作可推送的远程仓库。
```sh
git clone LocalAI-Center.bundle LocalAI-Center
cd LocalAI-Center/macos
git remote rename origin offline
git switch -c mac64/ui
./manage.sh test
```
修改后先停止服务、退出菜单栏程序，再运行 ./manage.sh deploy。记录打印的回滚命令。重新打开应用验证页面、启动和聊天。脚本只部署 Python、HTML 和图标，不替换模型和环境。test 只做静态检查。

在线协作时请从审核分支提交 Pull Request，交由 hyuans 本人合并。
