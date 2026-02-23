import os
import spacy
import pandas as pd
import torch
from sentence_transformers import SentenceTransformer, util
import pyodbc
import logging
from dotenv import load_dotenv
from rake_nltk import Rake

# Load NLP model for keyword extraction
nlp = spacy.load("en_core_web_sm")

# Load Sentence-BERT model for semantic matching
sbert_model = SentenceTransformer("all-MiniLM-L6-v2")

# Load environment variables
load_dotenv('.env')
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Establish a connection to Azure SQL Server
def connect_to_azure_sql():
    try:
        conn_str = (
            f"DRIVER={{ODBC Driver 18 for SQL Server}};"
            f"SERVER={os.getenv('DB_HOST')},{os.getenv('DB_PORT', '1433')};"
            f"DATABASE={os.getenv('DB_NAME')};"
            f"UID={os.getenv('DB_USER')};"
            f"PWD={os.getenv('DB_PASSWORD')};"
            f"Encrypt=yes;TrustServerCertificate=yes;Connection Timeout=30;"
        )
        return pyodbc.connect(conn_str)
    except Exception as e:
        logger.error(f"Database connection error: {e}")
        exit(1)

# Ensure the userquery table exists
def ensure_userquery_table():
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        create_table_sql = """
        IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'UserQuery')
        CREATE TABLE UserQuery (
            id INT IDENTITY(1,1) PRIMARY KEY,
            user_query NVARCHAR(MAX),
            extracted_keywords NVARCHAR(MAX),  
            query_count INT DEFAULT 1,
            view_name NVARCHAR(255),
            created_at DATETIME DEFAULT GETDATE()
        );
        """
        cursor.execute(create_table_sql)
        conn.commit()
        logger.info("Ensured the 'UserQuery' table exists.")
    except Exception as e:
        logger.error(f"Error ensuring UserQuery table: {e}")
    finally:
        cursor.close()
        conn.close()

# Check if the query already exists in the UserQuery table
def check_existing_view(keywords, user_query):
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        keywords_str = ', '.join(sorted(keywords))  # Join the keywords into a string
        query = "SELECT view_name, query_count FROM UserQuery WHERE extracted_keywords = ?"
        cursor.execute(query, (keywords_str,))
        result = cursor.fetchone()
        
        if result:
            # If view already exists, increment query count in the database
            query_count = result[1] + 1
            update_query = """
            UPDATE UserQuery 
            SET query_count = ? 
            WHERE extracted_keywords = ?;
            """
            cursor.execute(update_query, (query_count, keywords_str))
            conn.commit()
            logger.info(f"Existing view found for keywords: {keywords_str}. Incrementing query count to {query_count}.")
            return result[0], query_count  # Return the view_name and updated query count
        else:
            # If the query doesn't exist, return None for view_name
            logger.info(f"No existing view found for keywords: {keywords_str}. Proceeding to create a new view.")
            return None, 0
    except Exception as e:
        logger.error(f"Error checking existing view: {e}")
        return None, 0
    finally:
        cursor.close()
        conn.close()

# Store a new view along with the query count and keywords
def store_view(user_query, keywords, view_name, query_count):
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        keywords_str = ', '.join(sorted(keywords))  # Join keywords into a string
        insert_sql = """
        INSERT INTO UserQuery (user_query, extracted_keywords, view_name, query_count) 
        VALUES (?, ?, ?, ?)
        """
        cursor.execute(insert_sql, (user_query, keywords_str, view_name, query_count))
        conn.commit()
        logger.info(f"Stored view '{view_name}' for query: {user_query} with keywords: {keywords_str} (Count: {query_count})")
    except Exception as e:
        logger.error(f"Error storing view: {e}")
    finally:
        cursor.close()
        conn.close()

# Extract keywords from the user's query
def extract_keywords(user_query):
    rake = Rake()
    rake.extract_keywords_from_text(user_query)
    rake_keywords = rake.get_ranked_phrases()
    doc = nlp(user_query)
    ner_entities = [ent.text for ent in doc.ents]
    keywords = list(set(rake_keywords + ner_entities))
    logger.info(f"Extracted Keywords: {keywords}")
    return keywords

# Fetch intent mappings from the database
def fetch_intent_mapping():
    conn = connect_to_azure_sql()
    query = "SELECT keywords, intent_keywords, intent_query_logic FROM dataset_name"
    df = pd.read_sql(query, conn)
    return df

# Match user intent using Sentence-BERT
def match_intent(user_query, intent_mapping, threshold=0.6):
    extracted_keywords = extract_keywords(user_query)
    
    # Filter out unnecessary words (like "give")
    important_keywords = [kw for kw in extracted_keywords if kw.lower() not in ["give", "me", "all", "get", "show", "find"]]
    
    # Check if there are still any important keywords left
    if not important_keywords:
        logger.warning("No important keywords found in user query. Returning no results.")
        print("No results found.")
        return None, []

    # Combine keywords and intent_keywords from the table
    intent_phrases = intent_mapping["keywords"].astype(str) + " " + intent_mapping["intent_keywords"].astype(str)
    user_embedding = sbert_model.encode(user_query, convert_to_tensor=True)
    intent_embeddings = sbert_model.encode(intent_phrases.tolist(), convert_to_tensor=True)
    similarities = util.pytorch_cos_sim(user_embedding, intent_embeddings)[0]
    best_idx = torch.argmax(similarities).item()
    best_score = similarities[best_idx].item()
    
    # Check if the best similarity score is above the threshold
    if best_score < threshold:
        logger.warning(f"No suitable match found for query: '{user_query}' (Best score: {best_score})")
        print("No results found.")
        return None, important_keywords

    # Get the best match and log it
    best_match = intent_mapping.iloc[best_idx]
    matched_intent = best_match['keywords'] + " " + best_match['intent_keywords']
    logger.info(f"Matched Intent: {matched_intent} (Score: {best_score:.2f})")

    # Log keywords that contributed to the query generation
    for keyword in important_keywords:
        if any(keyword.lower() in str(col).lower() for col in [best_match['keywords'], best_match['intent_keywords']]):
            logger.info(f"Keyword '{keyword}' contributed to query generation.")

    query_logic = f"SELECT * FROM vendors_demo WHERE {best_match['intent_query_logic']}"
    return query_logic, important_keywords


# Create a new SQL view
def create_view(view_name, query_logic):
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        create_view_sql = f"CREATE VIEW {view_name} AS {query_logic};"
        logger.info(f"Creating View: {create_view_sql}")
        cursor.execute(create_view_sql)
        conn.commit()
    except Exception as e:
        logger.error(f"View creation error: {e}")
    finally:
        cursor.close()
        conn.close()

# Execute the SQL view
def execute_query(view_name):
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        view_query = f"SELECT * FROM {view_name};"
        cursor.execute(view_query)
        results = cursor.fetchall()
        for row in results:
            print(row)
    except Exception as e:
        logger.error(f"Error executing view: {e}")
    finally:
        cursor.close()
        conn.close()

# Ensure the failed queries table exists
def ensure_failedqueries_table():
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        create_table_sql = """
        IF NOT EXISTS (SELECT * FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = 'FailedQueries')
        CREATE TABLE FailedQueries (
            id INT IDENTITY(1,1) PRIMARY KEY,
            user_query NVARCHAR(MAX),
            reason NVARCHAR(MAX),
            created_at DATETIME DEFAULT GETDATE()
        );
        """
        cursor.execute(create_table_sql)
        conn.commit()
        logger.info("Ensured the 'FailedQueries' table exists.")
    except Exception as e:
        logger.error(f"Error ensuring FailedQueries table: {e}")
    finally:
        cursor.close()
        conn.close()

# Log a failed query
def log_failed_query(user_query, reason):
    conn = connect_to_azure_sql()
    cursor = conn.cursor()
    try:
        insert_sql = "INSERT INTO FailedQueries (user_query, reason) VALUES (?, ?);"
        cursor.execute(insert_sql, (user_query, reason))
        conn.commit()
        logger.info(f"Logged failed query: {user_query} - Reason: {reason}")
    except Exception as e:
        logger.error(f"Error logging failed query: {e}")
    finally:
        cursor.close()
        conn.close()


# Main function
def main():
    initialize_tables()  # Ensures all necessary tables exist
    intent_mapping = fetch_intent_mapping()  # Fetches the intent mapping from the database
    
    while True:
        user_query = input("Enter a search query (or type 'exit' to stop): ")
        
        if user_query.lower() == "exit":
            break
        
        # Extract keywords from the user query
        keywords = extract_keywords(user_query)
        
        # Check if a view with the same keywords already exists
        view_name, query_count = check_existing_view(keywords, user_query)
        
        if view_name:
            # If the view exists, execute the query using the existing view
            logger.info(f"Using existing view: {view_name}")
            execute_query(view_name)
        else:
            # If the view doesn't exist, match intent and create a new view
            query_logic, _ = match_intent(user_query, intent_mapping)
            view_name = f"filtered_queryview_{abs(hash(user_query))}"
            create_view(view_name, query_logic)  # Create the new view
            store_view(user_query, keywords, view_name, query_count + 1)  # Store the new query data with updated query_count
            execute_query(view_name)  # Execute the newly created view

# Call table creation functions on startup
def initialize_tables():
    ensure_userquery_table()
    ensure_failedqueries_table()

if __name__ == "__main__":
    main()
