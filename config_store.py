import json
from pathlib import Path
CONFIG_VERSION = 1
DEFAULT_CONFIG_PATH = Path(__file__).resolve().with_name("lecture_robber_config.json")
def load_config(path):
    with Path(path).open("r", encoding="utf-8") as file:
        data = json.load(file)
    if not isinstance(data, dict):
        raise ValueError("配置文件格式错误：根节点必须是对象。")
    return data
def save_config(path, config):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": CONFIG_VERSION, **config}
    with target.open("w", encoding="utf-8") as file:
        json.dump(payload, file, ensure_ascii=False, indent=2)
        file.write("\n")
