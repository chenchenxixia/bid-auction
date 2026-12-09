# 贡献指南

感谢参与改进本项目。

## 开发环境

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

## 提交前检查

- `pytest` 全部通过；
- 新增接口需要补充对应测试；
- 前端改动请在桌面端和移动端各验证一次；
- 不要提交 `data/`、`*.db`、`.env` 或任何真实客户数据 / 服务器凭据；
- 保持单进程部署假设；如引入多进程方案，请同时实现跨进程广播。

## 代码风格

- Python 使用 4 空格缩进，保持现有模块职责划分；
- 前端为原生 JS，不引入构建工具；
- 所有用户输入在写入 `innerHTML` 前必须经过 `esc()` 转义。
