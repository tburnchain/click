/** 가게(빌더) 종류별 표시 정보 — 랜딩과 대시보드가 함께 쓴다. 가격·이름은 API(/builders)가 원본이다. */
import article from "../assets/models/article.webp";
import blog from "../assets/models/blog.webp";
import boutique from "../assets/models/boutique.webp";
import coupon from "../assets/models/coupon.webp";
import deal from "../assets/models/deal.webp";
import directory from "../assets/models/directory.webp";
import enterprise from "../assets/models/enterprise.webp";
import general from "../assets/models/general.webp";
import google_ads from "../assets/models/google_ads.webp";
import mixed from "../assets/models/mixed.webp";
import ranking from "../assets/models/ranking.webp";
import search from "../assets/models/search.webp";
import shopping from "../assets/models/shopping.webp";

export interface KindInfo {
  label: string; img: string; ground: string; cost: number;
  line: string; fit: string; has: string[];
}

export const KIND: Record<string, KindInfo> = {
  shopping: { label: "쇼핑형", img: shopping, ground: "#dbe6ff", cost: 30,
    line: "상품을 진열하고 상세 페이지까지 갖춘 쇼핑몰", fit: "여러 상품을 폭넓게 팔고 싶을 때",
    has: ["카드 진열과 검색", "상품별 상세 페이지", "비슷한 상품 추천"] },
  deal: { label: "핫딜형", img: deal, ground: "#ffdfd7", cost: 35,
    line: "가격표를 크게 건 특가 매장", fit: "가격이 가장 큰 매력인 상품에",
    has: ["낮은 가격부터 배치", "큰 가격표", "가격대별로 고르기"] },
  ranking: { label: "랭킹형", img: ranking, ground: "#dfe9f8", cost: 40,
    line: "순위로 골라 주는 베스트 목록", fit: "무엇을 살지 망설이는 방문자에게",
    has: ["1위부터 순위 진열", "추천순과 평점순 전환", "비교하기 쉬운 세로 목록"] },
  search: { label: "검색형", img: search, ground: "#d3e6ff", cost: 20,
    line: "검색창이 먼저 나오는 상품 포털", fit: "찾는 물건이 분명한 방문자에게",
    has: ["첫 화면 검색창", "입력하면 바로 결과", "가벼운 구성"] },
  coupon: { label: "쿠폰형", img: coupon, ground: "#ffe9bd", cost: 25,
    line: "상품을 티켓처럼 엮은 쿠폰북", fit: "무료 앱이나 혜택을 모아 보여 줄 때",
    has: ["티켓 모양 상품 카드", "가격이 적힌 절취선", "분류별로 넘겨 보기"] },
  boutique: { label: "감성 셀렉트샵", img: boutique, ground: "#f8ddd4", cost: 50,
    line: "룩북처럼 보여 주는 편집 매장", fit: "패션·리빙처럼 분위기가 중요한 상품에",
    has: ["큰 사진 중심 룩북", "여백을 살린 편집", "엄선한 상품 구성"] },
  directory: { label: "가격비교형", img: directory, ground: "#cfeee8", cost: 55,
    line: "가격을 표로 늘어놓는 비교 카탈로그", fit: "가전·전자처럼 가격이 기준인 상품에",
    has: ["가격 비교 표", "분류별 정렬", "한 화면에 많은 상품"] },
  blog: { label: "리뷰 블로그형", img: blog, ground: "#d5efe6", cost: 40,
    line: "글 속에서 상품을 추천하는 블로그", fit: "설명을 곁들여 소개하고 싶을 때",
    has: ["글과 상품을 한 흐름으로", "본문 속 상품 버튼", "큰 사진과 읽기 편한 글"] },
  article: { label: "기사형", img: article, ground: "#dde4f1", cost: 40,
    line: "기사 사이에 상품을 싣는 매거진", fit: "콘텐츠로 방문자를 모을 때",
    has: ["매거진 기사 화면", "본문 상품 삽입", "읽기 편한 긴 글"] },
  google_ads: { label: "구글광고 전용", img: google_ads, ground: "#d3e2ff", cost: 45,
    line: "광고로 들어온 손님을 위한 착지 페이지", fit: "구글 광고를 직접 집행할 때",
    has: ["전환 추적과 리마케팅", "광고 유입 경로 기록", "애드센스 광고 자리"] },
  mixed: { label: "혼합형", img: mixed, ground: "#ffe3c4", cost: 60,
    line: "검색·쇼핑·기사를 한곳에 쌓은 허브", fit: "사이트 하나로 다 하고 싶을 때",
    has: ["검색과 진열을 함께", "상품 상세 페이지", "섹션별 구성"] },
  enterprise: { label: "기업형", img: enterprise, ground: "#d6e4ee", cost: 100,
    line: "브랜드를 앞세운 고급 몰", fit: "회사 이름으로 운영할 때",
    has: ["브랜드 중심 첫 화면", "4열 상품 진열", "상품 상세 페이지"] },
  general: { label: "일반형", img: general, ground: "#d9efdc", cost: 10,
    line: "링크만 깔끔하게 모은 목록", fit: "SNS 프로필 링크로 쓸 때",
    has: ["한 줄 상품 목록", "가장 빠른 첫 화면", "가장 적은 포인트"] },
};
export const KIND_ORDER = Object.keys(KIND);
export const kindOf = (k: string): KindInfo => KIND[k] ?? KIND.general;
