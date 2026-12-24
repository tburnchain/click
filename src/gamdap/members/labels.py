"""공급원이 준 분류명을 가게에 걸 한국어로. 저장값은 그대로 두고 화면에서만 바꾼다."""

from __future__ import annotations

# 광고·결제 정책상 어떤 가게에도 걸 수 없는 분류
ADULT_GENRES = frozenset({"erotica", "성인", "에로티카", "官能", "官能小説", "アダルト"})

_KO = {
    # Apple 앱
    "Books": "도서", "Book": "도서", "Business": "비즈니스", "Developer Tools": "개발 도구",
    "Education": "교육", "Entertainment": "엔터테인먼트", "Finance": "금융", "Food & Drink": "음식",
    "Games": "게임", "Graphics & Design": "그래픽과 디자인", "Health & Fitness": "건강과 운동",
    "Lifestyle": "라이프스타일", "Magazines & Newspapers": "잡지와 신문", "Medical": "의료",
    "Music": "음악", "Navigation": "내비게이션", "News": "뉴스", "Photo & Video": "사진과 비디오",
    "Productivity": "생산성", "Reference": "참고 자료", "Shopping": "쇼핑",
    "Social Networking": "소셜", "Sports": "스포츠", "Travel": "여행", "Utilities": "유틸리티",
    "Weather": "날씨",
    # 음악
    "Alternative": "얼터너티브", "Ambient": "앰비언트", "Classical": "클래식",
    "Classical Crossover": "클래식 크로스오버", "Country": "컨트리", "Dance": "댄스",
    "Easy Listening": "이지 리스닝", "Electronic": "일렉트로닉", "Hard Rock": "하드 록",
    "Hip-Hop": "힙합", "Hip-Hop/Rap": "힙합", "Rap": "힙합", "Holiday": "캐럴", "House": "하우스",
    "Indie Rock": "인디 록", "Instrumental": "연주곡", "J-Pop": "J-Pop", "Jazz": "재즈",
    "K-Pop": "K-Pop", "Korean Hip-Hop": "한국 힙합", "Latin": "라틴", "Musicals": "뮤지컬",
    "New Age": "뉴에이지", "Pop": "팝", "Pop Latino": "라틴 팝", "R&B/Soul": "R&B 소울",
    "Reggae": "레게", "Rock": "록", "Singer/Songwriter": "싱어송라이터", "Soundtrack": "사운드트랙",
    "TV Soundtrack": "사운드트랙", "Children's Music": "어린이 음악", "Vocal Pop": "보컬",
    "Vocal": "보컬",
    # 책·오디오북·팟캐스트
    "Biographies & Memoirs": "전기", "Business & Personal Finance": "경제와 재테크",
    "Comedy": "코미디", "Fiction": "소설", "History": "역사", "Investing": "투자",
    "Kids & Young Adults": "어린이와 청소년", "Language Learning": "언어 학습",
    "Mysteries & Thrillers": "추리와 스릴러", "News Commentary": "시사", "Nonfiction": "논픽션",
    "Religion & Spirituality": "종교", "Romance": "로맨스", "Sci-Fi & Fantasy": "SF와 판타지",
    "Science": "과학", "Science & Nature": "과학과 자연", "Self-Development": "자기계발",
    "Sports & Outdoors": "스포츠와 야외", "Tech News": "IT 뉴스", "Technology": "과학 기술",
    # 일본 스토어
    "アニメ": "애니메이션", "インストゥルメンタル": "연주곡", "エレクトロニック": "일렉트로닉",
    "オルタナティブ": "얼터너티브", "カントリー": "컨트리", "クラシック": "클래식",
    "クラシック・クロスオーバー": "클래식 크로스오버", "サウンドトラック": "사운드트랙",
    "TV サウンドトラック": "사운드트랙", "ジャズ": "재즈", "スムースジャズ": "재즈", "ダンス": "댄스",
    "ヒップホップ": "힙합", "ヒップホップ／ラップ": "힙합", "ホリデー": "캐럴", "ポップ": "팝",
    "ロック": "록", "R&B／ソウル": "R&B 소울", "シンガーソングライター": "싱어송라이터",
    # 예시 생활용품
    "beauty": "화장품", "fragrances": "향수", "furniture": "가구", "groceries": "식료품",
    "home-decoration": "인테리어 소품", "kitchen-accessories": "주방용품", "laptops": "노트북",
    "mens-shirts": "남성 셔츠", "mens-shoes": "남성 신발", "mens-watches": "남성 시계",
    "mobile-accessories": "휴대폰 용품", "motorcycle": "오토바이", "skin-care": "스킨케어",
    "smartphones": "스마트폰", "sports-accessories": "운동용품", "sunglasses": "선글라스",
    "tablets": "태블릿", "tops": "상의와 원피스", "vehicle": "자동차", "womens-bags": "가방",
    "womens-dresses": "원피스", "womens-jewellery": "액세서리", "womens-shoes": "구두",
    "womens-watches": "시계",
}


def category_label(raw: str | None) -> str | None:
    return _KO.get(raw, raw) if raw else None


def is_adult(raw: str | None) -> bool:
    return bool(raw) and raw.strip().lower() in ADULT_GENRES


# 체험 가게에 거는 예시 생활용품: 공급원 제목 → 한국어 이름. 진열 순서이기도 하다.
# 여러 분류가 섞여 첫 화면에 나오도록 골랐고, 남의 상표가 이름인 상품은 뺐다.
EXAMPLE_GOODS = {
    "Table Lamp": "패브릭 갓 테이블 조명", "Mug Tree Stand": "철제 머그 걸이",
    "Women's Wrist Watch": "블랙 다이얼 손목시계", "Blue Women's Handbag": "블루 토트백",
    "Plant Pot": "세라믹 화분", "Classic Sun Glasses": "클래식 선글라스",
    "Chopping Board": "원목 도마", "Tartan Dress": "체크 원피스",
    "Honey Jar": "벌꿀", "Green Crystal Earring": "그린 크리스털 귀걸이",
    "Carbon Steel Wok": "카본 스틸 웍", "Red Shoes": "레드 힐 구두",
    "Bedside Table African Cherry": "체리목 협탁", "Red Lipstick": "레드 립스틱",
    "Tennis Racket": "테니스 라켓", "Blue & Black Check Shirt": "블루 체크 셔츠",
    "House Showpiece Plant": "스탠드 화분", "White Faux Leather Backpack": "화이트 가죽 백팩",
    "Hand Blender": "핸드 블렌더", "Blue Frock": "물방울 원피스",
    "Spice Rack": "양념통 세트", "Tropical Earring": "나뭇잎 귀걸이",
    "Eyeshadow Palette with Mirror": "거울 달린 아이섀도 팔레트", "Basketball": "농구공",
    "Lunch Box": "도시락통", "Golden Shoes Woman": "골드 구두",
    "Family Tree Photo Frame": "가족나무 액자", "Sunglasses": "투명테 선글라스",
    "Silver Pot With Glass Cap": "유리 뚜껑 냄비", "Gray Dress": "그레이 원피스",
    "Citrus Squeezer Yellow": "레몬 스퀴저", "Watch Gold for Women": "골드 손목시계",
    "Women Handbag Black": "블랙 핸드백", "Microwave Oven": "전자레인지",
    "Red Nail Polish": "레드 매니큐어", "Man Plaid Shirt": "플래드 셔츠",
    "Decoration Swing": "라탄 그네 의자", "Wooden Rolling Pin": "원목 밀대와 도마",
    "Short Frock": "민트 미니 원피스", "Football": "축구공",
    "Green Oval Earring": "그린 원형 귀걸이", "Black Whisk": "블랙 거품기",
    "Powder Canister": "루스 파우더", "Black & Brown Slipper": "브라운 구두",
    "Volleyball": "배구공", "Bamboo Spatula": "대나무 뒤집개", "Selfie Lamp with iPhone": "휴대폰 셀피 조명",
    "Glass": "유리컵", "Party Glasses": "파티 안경", "Black Aluminium Cup": "블랙 알루미늄 컵",
}
