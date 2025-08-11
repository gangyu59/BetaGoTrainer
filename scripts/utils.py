def to_json_safe(obj):
    import numpy as np
    import torch

    if isinstance(obj, (np.integer, int)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return float(obj)
    elif isinstance(obj, torch.Tensor):
        return to_json_safe(obj.tolist())
    elif isinstance(obj, dict):
        return {k: to_json_safe(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [to_json_safe(v) for v in obj]
    elif isinstance(obj, tuple):
        return tuple(to_json_safe(v) for v in obj)
    else:
        return obj



def append_log(msg: str):
    print(msg)
    status["logs"].append(msg)
    status["last_updated"] = datetime.datetime.now().isoformat()
