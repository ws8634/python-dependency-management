# 依赖管理方案对比

## 项目要求

对比 poetry、pipenv、requirements.txt 三种依赖管理方案的优劣，说明企业级项目依赖锁定与环境隔离最佳实践。

## 核心要点

1. requirements.txt 方案
2. pipenv 方案
3. poetry 方案
4. 三种方案优劣对比
5. 企业级最佳实践

## 参考实现

### 安装

```bash
pip install -e .
```

### 生成锁文件

**requirements 路线（使用 pip-tools）：**
```bash
# 安装 pip-tools
pip install pip-tools

# 编辑 requirements.in，然后执行
pip-compile requirements.in

# 或者为不同目录生成
cd samples/golden && pip-compile requirements.in
cd samples/drift && pip-compile requirements.in
```

**Pipenv 路线：**
```bash
# 编辑 Pipfile，然后执行
pipenv lock

# 或者为不同目录生成
cd samples/golden && pipenv lock
cd samples/drift && pipenv lock
```

**Poetry 路线：**
```bash
# 编辑 pyproject.toml，然后执行
poetry lock

# 或者为不同目录生成
cd samples/golden && poetry lock
cd samples/drift && poetry lock
```

### 运行 check 命令

```bash
# 使用 samples/golden 中的锁定文件
python -m depharmony check \
    --requirements-path samples/golden/requirements.txt \
    --pipenv-path samples/golden/Pipfile.lock \
    --poetry-path samples/golden/poetry.lock

# JSON 输出格式
python -m depharmony check --json \
    --requirements-path samples/golden/requirements.txt \
    --pipenv-path samples/golden/Pipfile.lock \
    --poetry-path samples/golden/poetry.lock

# 查看帮助
python -m depharmony check --help
```

### 运行 pytest

```bash
# 安装测试依赖
pip install -e ".[test]"

# 运行所有测试
pytest tests/ -v

# 或者
python -m pytest tests/ -v
```

### 退出码说明

| 退出码 | 含义 |
|--------|------|
| 0 | 三轨锁定在归一化包名层面一致且直接依赖核对通过 |
| 1 | 配置或解析类错误（如锁文件格式错误、不一致检测） |
| 2 | 运行时错误（如 `pipenv` 或 `poetry` 可执行文件未找到） |

### 关于离线测试

本项目的测试使用检入的锁定文件快照（位于 `samples/` 目录），**不依赖外网**即可运行。

从零重建锁文件（重新执行 `pip-compile`、`pipenv lock`、`poetry lock`）仍需要访问 PyPI 索引服务。
