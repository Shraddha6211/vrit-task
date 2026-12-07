once I separated all the token calls by steps, I found that most of the cost was the reply prompt. 
original file ignored .env. made it load in the file.
fix size chunking caused the retriever to miss the actual price number so the model replaced it with a believable number. from id c002, kb was chunked at 800 character so price fell under chunk1 and since it is found by keyword overlap, it missed chunk 1 but returned the surrounding chunks.
each msg takes ~7 seconds because of 4 calls being made.
every romanized nepali reply came back in devanagiri
provider calls: ~4 per msg, some used 5 as well
latency: ~7sec. 
cost by step: reply has higher input token than other so costs more.
