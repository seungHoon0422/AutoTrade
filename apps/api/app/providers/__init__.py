"""표시용 시세 공급자 (S11, D106~D117). 구조: docs/steps/S11.arch.md.

base(도메인 모델·기능 Protocol·오류) · auth · http · config · registry · cache · toss/ · fdr/ · fake/.
판단 코드(backtest·runs·proposer·proposals·versions·guardrails)는 이 패키지를 import하지 않는다 (D72·D115).
주문·계좌 기능은 인터페이스에도 없다 (D92).
"""
