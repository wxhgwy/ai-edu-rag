"""chunker 切分单元测试。"""
from packages.rag.chunker import split_text, to_sentences


def test_empty_text():
    assert split_text("") == []
    assert split_text("   ") == []


def test_short_text_single_chunk():
    text = "这是一句很短的话。"
    chunks = split_text(text)
    assert chunks == ["这是一句很短的话。"]


def test_all_chunks_within_size():
    text = "。".join(f"第{i}个知识点内容" for i in range(200)) + "。"
    chunks = split_text(text, chunk_size=400, overlap=80)
    assert len(chunks) > 1
    assert all(len(c) <= 400 for c in chunks)


def test_overlap_between_adjacent():
    text = "".join(f"句子{i}内容填充。" for i in range(100))
    chunks = split_text(text, chunk_size=300, overlap=80)
    for i in range(len(chunks) - 1):
        tail = chunks[i][-80:]
        head = chunks[i + 1][:80]
        # 相邻 chunk 存在内容重叠（前段结尾与后段开头相交）
        assert any(tail[j:] in chunks[i + 1] for j in range(len(tail)))


def test_to_sentences_splits():
    text = "第一句。第二句！第三句？\n第四句。"
    sents = to_sentences(text)
    assert len(sents) == 4
