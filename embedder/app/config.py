from pydantic_settings import BaseSettings

# Instruction mặc định cho câu truy vấn, lấy từ config_sentence_transformers.json của model.
DEFAULT_QUERY_INSTRUCTION = (
    "Given a web search query, retrieve relevant passages that answer the query"
)


class Settings(BaseSettings):
    embed_model: str = "Qwen/Qwen3-Embedding-0.6B"
    embed_model_revision: str = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
    embed_threads: int = 4
    embed_max_batch: int = 64
    # Giới hạn token mỗi câu để không tràn RAM trên CPU; đoạn nguồn khoảng 400–500 token.
    embed_max_seq_length: int = 1024
    embed_query_instruction: str = DEFAULT_QUERY_INSTRUCTION
