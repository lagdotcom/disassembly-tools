def chunk_array[T](array: list[T], size: int):
    chunk: list[T] = []
    chunks: list[list[T]] = []
    for item in array:
        chunk.append(item)
        if len(chunk) >= size:
            chunks.append(chunk)
            chunk = []

    if len(chunk):
        chunks.append(chunk)

    return chunks
