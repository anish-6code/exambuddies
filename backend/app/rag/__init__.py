"""ExamBuddies' own retrieval-augmented summarizer, written from scratch with NumPy.

Nothing here calls an AI service or downloads a pretrained model:

- ``text``      splits pages into sentences and chunks
- ``word2vec``  a skip-gram neural network that learns word vectors from your own document
- ``encoder``   turns sentences and chunks into vectors (SIF weighting)
- ``store``     a vector database: exact search, or an IVF index built with our own k-means
- ``retrieve``  hybrid search: vector similarity + BM25 keywords, merged by reciprocal rank fusion
- ``summarize`` extractive summary: TextRank centrality + query relevance + MMR, with page citations
- ``engine``    builds, saves and loads the index of one document
"""
