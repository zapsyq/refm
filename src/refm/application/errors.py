"""应用层错误"""


class AnalysisError(Exception):
    """分析失败"""


class AudioImportError(Exception):
    """导入失败时抛出的可读错误"""
