import streamlit as st
import sqlite3
import pandas as pd

st.set_page_config(page_title="食中毒事件データベース", page_icon="🍣", layout="wide")

DB_PATH = "food_poisoning.db"

@st.cache_resource
def get_connection():
    return sqlite3.connect(DB_PATH, check_same_thread=False)

def get_filter_options(col):
    conn = get_connection()
    df = pd.read_sql(f"SELECT DISTINCT {col} FROM incidents WHERE {col} IS NOT NULL AND {col} != '' ORDER BY {col}", conn)
    return df[col].tolist()

def main():
    st.title("🍣 食中毒事件データベース (2000 - 2026)")
    st.markdown("""
    厚生労働省が公開している「過去の食中毒事件一覧」を検索・集計できるツールです。
    
    * **全文検索**: 原因食品（例: ひらめ、カキ）、発生場所、原因施設などのキーワードで高速に検索できます。
    * **フィルタリング**: 左側のサイドバーから、発生年、都道府県、病因物質、原因施設を指定して絞り込みが可能です。
    * **統計グラフ**: 絞り込んだデータの「年別推移」や「病因物質・原因施設 TOP10」を即座に可視化します。
    """)
    
    # Sidebar Filters
    st.sidebar.header("🔍 フィルタリング")
    
    search_term = st.sidebar.text_input("全文検索 (原因食品、施設、場所など)")
    
    conn = get_connection()
    min_year, max_year = pd.read_sql("SELECT MIN(year), MAX(year) FROM incidents", conn).iloc[0]
    # デフォルトで全期間を選択状態にする
    years = st.sidebar.slider("発生年", int(min_year), int(max_year), (int(min_year), int(max_year)))
    
    prefectures = st.sidebar.multiselect("都道府県", get_filter_options("prefecture"))
    pathogens = st.sidebar.multiselect("病因物質", get_filter_options("pathogen"))
    facilities = st.sidebar.multiselect("原因施設", get_filter_options("facility_type"))
    
    # Build Query
    query = "SELECT * FROM incidents WHERE year >= ? AND year <= ?"
    params = [years[0], years[1]]
    table_prefix = ""
    
    if search_term:
        # FTS5 search (using i.* to only get table columns, joining on rowid)
        query = """
        SELECT i.* FROM incidents i 
        JOIN incidents_fts f ON i.id = f.rowid 
        WHERE i.year >= ? AND i.year <= ? AND incidents_fts MATCH ?
        """
        table_prefix = "i."
        # Wrap in quotes for exact match / FTS safety
        safe_term = search_term.replace('"', '""')
        params.append(f'"{safe_term}"')
        
    if prefectures:
        placeholders = ",".join(["?"] * len(prefectures))
        query += f" AND {table_prefix}prefecture IN ({placeholders})"
        params.extend(prefectures)
        
    if pathogens:
        placeholders = ",".join(["?"] * len(pathogens))
        query += f" AND {table_prefix}pathogen IN ({placeholders})"
        params.extend(pathogens)
        
    if facilities:
        placeholders = ",".join(["?"] * len(facilities))
        query += f" AND {table_prefix}facility_type IN ({placeholders})"
        params.extend(facilities)
        
    query += f" ORDER BY {table_prefix}year DESC, {table_prefix}incident_date DESC LIMIT 10000" # Limit to prevent browser lag on very broad queries
    
    # Load Data
    try:
        df = pd.read_sql(query, conn, params=params)
    except Exception as e:
        st.error(f"クエリの実行中にエラーが発生しました: {e}")
        return
    
    # KPIs
    st.markdown("### 📊 サマリー (現在表示中のデータ)")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("表示件数", f"{len(df):,} 件" + (" (最大10,000件)" if len(df) == 10000 else ""))
    col2.metric("総患者数", f"{df['num_patients'].sum():,} 人")
    col3.metric("総死者数", f"{df['num_deaths'].sum():,} 人")
    col4.metric("平均患者数/件", f"{df['num_patients'].mean():.1f} 人" if len(df)>0 else "0 人")
    
    if len(df) == 0:
        st.warning("条件に一致するデータがありません。")
        return
        
    # Charts
    st.markdown("### 📈 統計グラフ")
    tab1, tab2, tab3 = st.tabs(["年別事件数", "病因物質 TOP10", "原因施設 TOP10"])
    
    with tab1:
        yearly_counts = df.groupby('year').size().reset_index(name='事件数')
        st.bar_chart(yearly_counts.set_index('year')['事件数'], height=300)
        
    with tab2:
        pathogen_counts = df['pathogen'].value_counts().head(10).sort_values(ascending=True)
        st.bar_chart(pathogen_counts, horizontal=True, height=350)
        
    with tab3:
        facility_counts = df['facility_type'].value_counts().head(10).sort_values(ascending=True)
        st.bar_chart(facility_counts, horizontal=True, height=350)
        
    # Data Table
    st.markdown("### 📋 個別事件データ")
    st.dataframe(
        df[["year", "incident_date", "prefecture", "pathogen", "causal_food", "facility_type", "location", "num_patients", "num_deaths"]],
        use_container_width=True,
        hide_index=True,
        column_config={
            "year": st.column_config.NumberColumn("年", format="%d"),
            "incident_date": "発生月日",
            "prefecture": "都道府県",
            "pathogen": "病因物質",
            "causal_food": "原因食品",
            "facility_type": "原因施設",
            "location": "発生場所",
            "num_patients": st.column_config.NumberColumn("患者数", format="%d"),
            "num_deaths": st.column_config.NumberColumn("死者数", format="%d"),
        }
    )

if __name__ == "__main__":
    main()
