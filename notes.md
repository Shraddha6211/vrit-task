nepali kb  files were not same as english files. they're shorter but english file has everything. so english can be considered as source. 
opening hours said, first day of dashian is closed but ghatasthapana is a normal day. But ghatasthapana is the first day.
once I separated all the token calls by steps, I found that most of the cost was the reply prompt. 
original file ignored .env. made it load in the file.
fix size chunking caused the retriever to miss the actual price number so the model replaced it with a believable number. from id c002, kb was chunked at 800 character so price fell under chunk1 and since it is found by keyword overlap, it missed chunk 1 but returned the surrounding chunks.
c001 said premium was 7000 and c002 said 6000. both should be 8500/9000
all romanized nepali was getting reply in devanagiri.
each msg takes ~7 seconds because of 4 calls being made.
every romanized nepali reply came back in devanagiri
provider calls: ~4 per msg, some used 5 as well
latency: ~7sec. 
cost by step: reply has higher input token than other so costs more.

Label audit: I checked the answer key with actual kb information and found that some answers in the answer key were mistake. wrong labels would make my eval harness to mark correct bot answers as wrong, so I audited labels before building metrics on them
I checked the numbers first because prices are costly thing to get wrong and checking number can be done with code saving model cost, to trust the numbers first in task. First I got 23 warnings because I checked for every number in the conversation, is it really in the relevant kb? 
that flagged devanagiri numbers as well, because they weren't converted to english. once I converted it, the flags dropped to 7. one of which includes 12hr and 24 hr time format issue.
leading zeros: 07 and 7 
real error was the price mistake in c041. and some were false alarm like c002 showed sum of 8500 and 500 as 9000, which was correct but didn't match the number. 