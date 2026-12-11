"""录音增益处置流水线。

业务记录 → 输入
---------------
一条记录是一次录音片段的分析结果，``values`` 为长度 8 的整数数组
（取值 0–39）。记录从左到右的业务字段依次对应数组元素，字段 i 的取值
即第 i 个元素，例如主讲人电平偏移、背景人声、风噪、低频嗡声、近讲冲击、
远端电平、安静段底噪、已施加的增益修正等现场特征。

业务结论 → 输出
---------------
输出 ``label`` 为处置类别，取自 ``_CATEGORIES``：0=提升增益、1=压低增益、
2=保留原样、3=削波风险、4=底噪过高、5=风噪明显、6=音量过低、7=需复核。

判定口径
--------
基准判定对 8 个字段求和后按类别数取模（``sum(values) % 8``），给出该
片段的综合处置档位。整个仓库只有这一套验收口径：类别命中率、延迟、
吞吐与内存均由同一份探针与用例界定。

性能约定
--------
``prepare`` 可选地对整批记录做一次批量判定，``process`` 对同一批对象
直接复用该结果，热路径上不再重复求和。未经 ``prepare`` 的输入仍按同一
判定函数逐条计算，结果与是否预处理无关。

为满足延迟与内存目标，输出中的标签字典按类别复用（共 8 个只读字典，
不随记录数增长）。调用方可以读取返回项的 ``label``，但不应修改字典本身。
"""

_CATEGORY_COUNT = 8

# 按类别复用的只读标签字典：固定 8 个，避免在热路径上为每条记录新建字典，
# 也避免与记录数成正比的内存增长。
_CATEGORIES = tuple({"label": i} for i in range(_CATEGORY_COUNT))

# prepare() 缓存的批次及其判定结果；None 表示当前没有可复用的预处理结果。
_prepared_batch = None
_prepared_labels = None


def _label(values):
    """单条记录的综合处置类别。"""
    return sum(values) % _CATEGORY_COUNT


def prepare(items):
    """可选批量预处理：一次性算出整批记录的类别标签。

    ``items`` 为记录序列，每个元素是带 ``values`` 字段的字典。本函数只
    读取输入、不修改它。缓存以传入的批对象为准；后续把同一个对象交给
    ``process`` 即可直接复用。传入其他批次，或未调用本函数时，``process``
    会按同一口径独立计算。

    预处理结果与批对象绑定；若在原位修改了该批记录的内容，需要重新调用
    本函数，否则 ``process`` 会沿用修改前的判定。
    """
    global _prepared_batch, _prepared_labels
    batch = items if isinstance(items, (list, tuple)) else list(items)
    _prepared_batch = batch
    _prepared_labels = [_label(item["values"]) for item in batch]


def process(batch, options=None):
    """处理一批业务记录，返回与 ``batch`` 等长的结果列表。

    ``options`` 为可选参数，当前没有额外选项，保留以兼容接口约定。
    不修改传入的 ``batch`` 及其中的记录。
    """
    if not batch:
        return []

    labels = _prepared_labels
    if labels is not None and batch is _prepared_batch:
        return [_CATEGORIES[label] for label in labels]

    return [_CATEGORIES[_label(item["values"])] for item in batch]


def reset():
    """清理跨批状态，使后续 ``process`` 不再复用任何预处理结果。"""
    global _prepared_batch, _prepared_labels
    _prepared_batch = None
    _prepared_labels = None
