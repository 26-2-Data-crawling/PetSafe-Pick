"""R1: Sentence-BERT 기반 추천 (원료 단위 임베딩 평균).

R0(TF-IDF)는 글자가 같아야 비슷하다고 보기 때문에 한글/영어 원재료가 섞인 데이터에서
같은 언어끼리만 이웃이 된다. R1은 다국어 SBERT로 원료를 벡터로 바꿔 '닭고기'와
'chicken'이 가깝게 놓이게 한다.

방식: 어휘(고유 원료 토큰)를 한 번만 임베딩 -> 제품 벡터 = 제품에 든 원료 벡터의 평균.
      (원재료 전체 문장을 넣으면 길이 제한으로 뒤쪽 원료가 잘리기 때문)
"""
import os

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from recommendation import tokenize

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"   # 다국어(한/영 포함), 약 470MB
CACHE = "data/processed/embeddings_r1.npz"              # 어휘 임베딩 캐시 (재실행 시간 절약)


def embed_tokens(tokens, encode_fn=None, model_name=MODEL_NAME):
    """고유 토큰 리스트 -> (n, d) 임베딩. encode_fn을 주면 모델 없이 테스트할 수 있다."""
    if encode_fn is None:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(model_name)
        encode_fn = lambda xs: model.encode(
            xs, batch_size=64, show_progress_bar=True, normalize_embeddings=True
        )
    return np.asarray(encode_fn(tokens))


def build_r1(df, encode_fn=None, cache=CACHE, position_decay=0.0, center_langs=False):
    """제품별 임베딩과 코사인 유사도 행렬을 만든다.

    center_langs: True면 한글/영어 제품 벡터에서 각 언어의 평균 벡터를 빼서
    '언어 성분'을 지운다. (평균 임베딩이 언어별로 뭉치는 현상을 줄이려는 실험 옵션)
    position_decay: 0이면 단순 평균. 원재료는 함량 순으로 적혀 있어 앞쪽 원료가
    더 중요하므로, 0보다 크게 주면 앞 원료의 가중치를 키운다 (예: 0.05).
    """
    token_lists = [tokenize(t) for t in df["ingredients_raw"]]
    vocab = sorted({t for toks in token_lists for t in toks})

    if cache and os.path.exists(cache):
        z = np.load(cache, allow_pickle=True)
        if list(z["vocab"]) == vocab:
            vecs = z["vecs"]
        else:
            vecs = embed_tokens(vocab, encode_fn)
    else:
        vecs = embed_tokens(vocab, encode_fn)
    if cache:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        np.savez(cache, vocab=np.array(vocab, dtype=object), vecs=vecs)

    idx = {t: i for i, t in enumerate(vocab)}
    P = np.zeros((len(df), vecs.shape[1]))
    for r, toks in enumerate(token_lists):
        if not toks:
            continue
        w = np.exp(-position_decay * np.arange(len(toks)))
        P[r] = (vecs[[idx[t] for t in toks]] * w[:, None]).sum(0) / w.sum()
    if center_langs:
        ko = df["ingredients_raw"].str.contains("[가-힣]").values
        for mask in (ko, ~ko):
            if mask.any():
                P[mask] -= P[mask].mean(axis=0)
    sim = cosine_similarity(P)
    return P, sim
