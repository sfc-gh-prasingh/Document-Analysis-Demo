"""
🏥  Document Management System
A Streamlit application for uploading and managing documents in Snowflake Cortex Search

This application allows users to:
1. Upload new documents to the Snowflake stage
2. View existing documents in the stage
3. Monitor document processing status
4. Manage and organize document collections

The uploaded documents will be automatically processed by the Cortex Search service.
Create your AI agent manually using the Cortex Search service in Snowflake Intelligence.

SETUP INSTRUCTIONS:
1. Deploy this file to your Snowflake Streamlit environment
2. Ensure your Cortex Search service is set up using the companion notebook
3. Update ALL configuration variables below - replace all <<PLACEHOLDER>> values
"""

import streamlit as st
import pandas as pd
import json
import io
import os
from datetime import datetime, timedelta
from snowflake.snowpark.context import get_active_session
from snowflake.snowpark.functions import col
# from snowflake.core import Root
# from snowflake.cortex import Complete  # Not needed for document management only

# =====================================
# 🔧 CONFIGURATION
# IMPORTANT: Replace ALL <<PLACEHOLDER>> values with your actual configuration
# These must match the values you used in the notebook setup
# =====================================

DATABASE_NAME = "<<PLACEHOLDER>>"              # e.g., "MY_SI_DEMO"
SCHEMA_NAME = "<<PLACEHOLDER>>"                  # e.g., "PUBLIC"
WAREHOUSE_NAME = "<<PLACEHOLDER>>"            
STAGE_NAME = "<<PLACEHOLDER>>"                    # e.g., "MY_DOCUMENT_STAGE"
PARSED_DOCS_TABLE = "<<PLACEHOLDER>>"     # e.g., "PARSED_DOCUMENTS_TABLE"
CHUNKS_TABLE = "<<PLACEHOLDER>>"               # e.g., "DOCUMENT_CHUNKS_TABLE"
SEARCH_SERVICE_NAME = "<<PLACEHOLDER>>" # e.g., "NAME_CORTEX_SEARCH_SERVICE"
TASK_PREFIX = "<<PLACEHOLDER>>"          # org name        
ORGANIZATION_NAME = "<<PLACEHOLDER>>"     
STAGE_FQN = "DB.SCHEMA.NAME"  # eg database.schema.my_stage_name

# Snowflake stage path
STAGE_PATH = f"@{DATABASE_NAME}.{SCHEMA_NAME}.{STAGE_NAME}"

# =====================================
# 🎯 STREAMLIT APP CONFIGURATION
# =====================================

st.set_page_config(
    page_title=f"{ORGANIZATION_NAME} Document Manager",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Initialize Snowflake session
@st.cache_resource
def init_session():
    return get_active_session()

session = init_session()

# =====================================
# 🛠️ UTILITY FUNCTIONS
# =====================================

@st.cache_data(ttl=300)  # Cache for 5 minutes
def get_stage_files():
    """Get list of files in the stage"""
    try:
        query = f"SELECT * FROM DIRECTORY('{STAGE_PATH}') ORDER BY LAST_MODIFIED DESC"
        return session.sql(query).to_pandas()
    except Exception as e:
        st.error(f"Error fetching stage files: {str(e)}")
        return pd.DataFrame()

@st.cache_data(ttl=300)
def get_parsed_documents():
    """Get list of parsed documents"""
    try:
        query = f"""
        SELECT 
            DOCUMENT_ID,
            FILE_NAME,
            RELATIVE_PATH,
            FILE_SIZE,
            FILE_TYPE,
            PARSED_AT
        FROM {DATABASE_NAME}.{SCHEMA_NAME}.{PARSED_DOCS_TABLE}
        ORDER BY PARSED_AT DESC
        """
        return session.sql(query).to_pandas()
    except Exception as e:
        st.error(f"Error fetching parsed documents: {str(e)}")
        return pd.DataFrame()

@st.cache_data(ttl=300)
def get_document_chunks(document_id=None):
    """Get document chunks, optionally filtered by document ID"""
    try:
        base_query = f"""
        SELECT 
            DOCUMENT_ID,
            FILE_NAME,
            CHUNK_ID,
            LEFT(CHUNK, 100) as CHUNK_PREVIEW,
            LENGTH(CHUNK) as CHUNK_LENGTH,
            CHUNKED_AT
        FROM {DATABASE_NAME}.{SCHEMA_NAME}.{CHUNKS_TABLE}
        """
        
        if document_id:
            query = base_query + f" WHERE DOCUMENT_ID = '{document_id}'"
        else:
            query = base_query + " ORDER BY CHUNKED_AT DESC LIMIT 100"
            
        return session.sql(query).to_pandas()
    except Exception as e:
        st.error(f"Error fetching document chunks: {str(e)}")
        return pd.DataFrame()

def upload_file_to_stage(uploaded_file, subfolder=""):
    """Upload a file to the Snowflake stage using PUT command"""
    try:
        import tempfile
        import os
        
        # Create temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{uploaded_file.name}", mode='wb') as tmp_file:
            tmp_file.write(uploaded_file.getvalue())
            tmp_file_path = tmp_file.name
        
        try:
            # Construct stage path
            stage_path = f"@{DATABASE_NAME}.{SCHEMA_NAME}.{STAGE_NAME}"
            if subfolder:
                stage_path += f"/{subfolder}"
            
            # Use PUT command to upload file
            #put_command = f"PUT  'file://{tmp_file_path}' {stage_path} AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
            #result = session.sql(put_command).collect()
            
             #Check if upload was successful
            if result and len(result) > 0:
                status = result[0].get('status', 'UNKNOWN')
                if 'UPLOADED' in str(status).upper() or 'SKIPPED' in str(status).upper():
                    return True, f"File uploaded successfully to {stage_path}"
                else:
                    return False, f"Upload failed with status: {status}"
            else:
                return False, "PUT command returned no results"
                
        finally:
            # Clean up temp file
            if os.path.exists(tmp_file_path):
                os.unlink(tmp_file_path)
                
    except Exception as e:
        # Capture the COMPLETE error message for support team
        full_error_msg = str(e)
        error_type = type(e).__name__
        
        # Log the complete error details
        error_details = {
            "error_type": error_type,
            "full_error": full_error_msg,
            "file_name": uploaded_file.name,
            "file_size": len(uploaded_file.getvalue()),
            "stage_path": f"@{DATABASE_NAME}.{SCHEMA_NAME}.{STAGE_NAME}",
            "subfolder": subfolder
        }
        
        # Store complete error in session state for debugging
        if 'upload_errors' not in st.session_state:
            st.session_state.upload_errors = []
        st.session_state.upload_errors.append(error_details)
        
        # Fallback: Store in table for manual processing
        return upload_to_table_fallback(uploaded_file, subfolder, full_error_msg)

def upload_to_table_fallback(uploaded_file, subfolder, error_msg):
    """Fallback method: store file in table for manual processing"""
    try:
        # Create file path
        file_path = f"{subfolder}/{uploaded_file.name}" if subfolder else uploaded_file.name
        
        # Get file content as bytes
        file_content = uploaded_file.getvalue()
        
        # Check file size limit
        if len(file_content) > 16 * 1024 * 1024:  # 16MB limit
            return False, "File too large for table storage. Use manual stage upload."
        
        # Convert to base64
        import base64
        file_content_b64 = base64.b64encode(file_content).decode('utf-8')
        
        # Create table if it doesn't exist
        session.sql(f"""
            CREATE TABLE IF NOT EXISTS {DATABASE_NAME}.{SCHEMA_NAME}.DOCUMENT_UPLOAD (
                file_name STRING,
                file_path STRING,
                file_content STRING,
                file_size NUMBER,
                upload_time TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP(),
                processed BOOLEAN DEFAULT FALSE
            )
        """).collect()
        
        # Insert file
        escaped_name = uploaded_file.name.replace("'", "''")
        escaped_path = file_path.replace("'", "''")
        
        session.sql(f"""
            INSERT INTO {DATABASE_NAME}.{SCHEMA_NAME}.DOCUMENT_UPLOAD 
            (file_name, file_path, file_content, file_size)
            VALUES ('{escaped_name}', '{escaped_path}', '{file_content_b64}', {len(file_content)})
        """).collect()
        
        # Return FULL error message for support team
        return True, f"File stored in upload table. ERROR: {error_msg}"
        
    except Exception as e:
        return False, f"Both upload methods failed. PUT Error: {error_msg} | Table Error: {str(e)}"

# Search functionality removed - users will create agents manually from the Cortex Search service

def trigger_document_processing():
    """Manually trigger document processing"""
    try:
        # Call the processing procedures
        # REPLACE WITH DATABSE NAME AND SCHEMA
        session.sql("CALL  placeholder_db.PUBLIC.PROCESS_NEW_DOCUMENTS()").collect()
        session.sql("CALL  placeholder.PUBLIC.CHUNK_DOCUMENTS()").collect()
        return True, "Document processing completed successfully"
    except Exception as e:
        return False, f"Processing failed: {str(e)}"

# =====================================
# 📱 STREAMLIT UI
# =====================================

st.title(f"🏥 {ORGANIZATION_NAME} Document Management System")
st.markdown("**Upload and manage your organizational documents for Snowflake Cortex AI**")
st.info("💡 **Tip**: After uploading documents, create your AI agent in Snowflake Intelligence using your Cortex Search service.")

# Sidebar for navigation
st.sidebar.title("📋 Navigation")
page = st.sidebar.selectbox(
    "Choose a page:",
    ["📁 Document Upload", "📊 Document Overview", "⚙️ System Management"]
)

# =====================================
# 📁 DOCUMENT UPLOAD PAGE
# =====================================

if page == "📁 Document Upload":
    st.header("📁 Upload New Documents")
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("Upload Files")
        
        # File uploader
        uploaded_files = st.file_uploader(
            "Choose files to upload",
            accept_multiple_files=True,
            type=['pdf', 'docx', 'doc', 'txt'],
            help="Supported formats: PDF, DOCX, DOC, TXT"
        )
        
        # Subfolder option
        subfolder = st.text_input(
            "Subfolder (optional)",
            placeholder="e.g., policies, procedures, reports",
            help="Organize files into subfolders within the stage"
        )
        
        # Upload button
        if uploaded_files:
            if st.button("🚀 Upload Files", type="primary"):
                with st.spinner("Uploading files..."):
                    success_count = 0
                    for uploaded_file in uploaded_files:
                        # If users selected a directory, remove any client-side path
                        filename = os.path.basename(uploaded_file.name)

                        # Turn Streamlit UploadedFile into a bytes stream
                        file_stream = io.BytesIO(uploaded_file.getvalue())
                        file_stream.seek(0)

                        # Upload to a subfolder in the stage. I called my subfolder 'inbox', please change as needed.
                        target = f"@{STAGE_FQN}/inbox/{filename}"

                        try:
                            session.file.put_stream(
                                file_stream,
                                target,
                                auto_compress=False,
                                overwrite=True,
                            )
                        except Exception as e:
                            st.error(f"Upload failed for {filename}: {repr(e)}")
                            raise
                        
                        success, message = upload_file_to_stage(uploaded_file, subfolder)
                        if success:
                            success_count += 1
                            st.success(f"✅ {uploaded_file.name}: {message}")
                        else:
                            st.error(f"❌ {uploaded_file.name}: {message}")
                    
                    if success_count > 0:
                        st.info(f"📋 {success_count} files uploaded successfully. They will be processed automatically within 1 hour, or you can trigger manual processing in the System Management section.")
                        # Clear cache to show new files
                        st.cache_data.clear()
                        
    
    with col2:
        st.subheader("📋 Upload Guidelines")
        st.markdown("""
        **Supported File Types:**
        - 📄 PDF documents
        - 📝 Word documents (.docx, .doc)
        - 📃 Text files (.txt)
        
        **Best Practices:**
        - Use descriptive file names
        - Organize files into subfolders
        - Files are automatically processed hourly
        - Maximum file size: 50MB per file
        
        **Processing Pipeline:**
        1. 📤 Upload to Snowflake stage
        2. 🔍 Parse document content (automatic)
        3. ✂️ Split into searchable chunks (automatic)
        4. 🧠 Index with Cortex Search (automatic)
        5. 🤖 Create AI agent in Snowflake Intelligence
        
        **⚠️ Streamlit Upload Limitations:**
        - Maximum file size: 16MB per file
        - For larger files, use manual stage upload
        - Complex file types may require manual upload
        
        **📋 Manual Upload Instructions:**
        If you encounter upload issues, manually upload files to:
        `{STAGE_PATH}`
        
        Using Snowflake CLI or SQL commands:
        ```sql
        PUT file://your_file.pdf @{STAGE_PATH} AUTO_COMPRESS=FALSE;
        ```
        """)

# =====================================
# 📊 DOCUMENT OVERVIEW PAGE
# =====================================

elif page == "📊 Document Overview":
    st.header("📊 Document Overview")
    
    # Metrics row
    col1, col2, col3, col4 = st.columns(4)
    
    stage_files = get_stage_files()
    parsed_docs = get_parsed_documents()
    chunks_df = get_document_chunks()
    
    with col1:
        st.metric("📁 Files in Stage", len(stage_files))
    
    with col2:
        st.metric("📄 Parsed Documents", len(parsed_docs))
    
    with col3:
        st.metric("✂️ Document Chunks", len(chunks_df))
    
    with col4:
        processing_rate = f"{len(parsed_docs) / max(len(stage_files), 1) * 100:.1f}%"
        st.metric("🔄 Processing Rate", processing_rate)
    
    # Tabs for different views
    tab1, tab2, tab3, tab4 = st.tabs(["📁 Stage Files", "📄 Parsed Documents", "✂️ Document Chunks","🔍 Upload Status"])
    
    with tab1:
        st.subheader("Files in Stage")
        if not stage_files.empty:
            # Add file size formatting
            stage_files['SIZE_MB'] = (stage_files['SIZE'] / 1024 / 1024).round(2)
            stage_files['LAST_MODIFIED'] = pd.to_datetime(stage_files['LAST_MODIFIED'])
            
            display_cols = ['RELATIVE_PATH', 'SIZE_MB', 'LAST_MODIFIED']
            st.dataframe(
                stage_files[display_cols],
                use_container_width=True,
                column_config={
                    "SIZE_MB": st.column_config.NumberColumn("Size (MB)", format="%.2f"),
                    "LAST_MODIFIED": st.column_config.DatetimeColumn("Last Modified")
                }
            )
        else:
            st.info("No files found in stage. Upload some documents to get started!")
    
    with tab2:
        st.subheader("Parsed Documents")
        if not parsed_docs.empty:
            parsed_docs['FILE_SIZE_MB'] = (parsed_docs['FILE_SIZE'] / 1024 / 1024).round(2)
            parsed_docs['PARSED_AT'] = pd.to_datetime(parsed_docs['PARSED_AT'])
            
            display_cols = ['FILE_NAME', 'FILE_TYPE', 'FILE_SIZE_MB', 'PARSED_AT']
            st.dataframe(
                parsed_docs[display_cols],
                use_container_width=True,
                column_config={
                    "FILE_SIZE_MB": st.column_config.NumberColumn("Size (MB)", format="%.2f"),
                    "PARSED_AT": st.column_config.DatetimeColumn("Parsed At")
                }
            )
        else:
            st.info("No documents have been parsed yet. Processing happens automatically every hour.")
    
    with tab3:
        st.subheader("Document Chunks")
        if not chunks_df.empty:
            chunks_df['CHUNKED_AT'] = pd.to_datetime(chunks_df['CHUNKED_AT'])
            
            st.dataframe(
                chunks_df,
                use_container_width=True,
                column_config={
                    "CHUNK_PREVIEW": st.column_config.TextColumn("Chunk Preview", width="large"),
                    "CHUNK_LENGTH": st.column_config.NumberColumn("Length"),
                    "CHUNKED_AT": st.column_config.DatetimeColumn("Chunked At")
                }
            )
        else:
            st.info("No document chunks created yet. Upload and process documents first.")
            
    with tab4:
        st.subheader("Upload Status & Diagnostics")
    
        # Test stage connectivity
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("🧪 Test Stage Access"):
                try:
                    result = session.sql(f"LIST {STAGE_PATH}").collect()
                    st.success(f"✅ Stage accessible. Found {len(result)} files.")
                except Exception as e:
                    st.error(f"❌ Stage access failed: {e}")
        
        with col2:
            if st.button("📋 Check Upload Table"):
                try:
                    upload_files = session.sql(f"""
                        SELECT file_name, file_size, upload_time, processed, error_msg
                        FROM {DATABASE_NAME}.{SCHEMA_NAME}.DOCUMENT_UPLOAD
                        ORDER BY upload_time DESC LIMIT 10
                    """).to_pandas()
                    
                    if not upload_files.empty:
                        st.dataframe(upload_files, use_container_width=True)
                    else:
                        st.info("No files in upload table")
                except Exception as e:
                    st.info("Upload table doesn't exist yet")
        
        # Manual transfer instructions
        st.markdown("### 📋 Manual Upload Instructions")
        st.code(f"""
    # Using SnowSQL:
    PUT file://path/to/your/file.pdf {STAGE_PATH} AUTO_COMPRESS=FALSE;
    
    # Using Snowflake Web Interface:
    # 1. Go to Data → Databases → {DATABASE_NAME} → {SCHEMA_NAME} → Stages
    # 2. Click on {STAGE_NAME}
    # 3. Click "Upload Files" button
        """, language="sql")

# =====================================
# ⚙️ SYSTEM MANAGEMENT PAGE
# =====================================

elif page == "⚙️ System Management":
    st.header("⚙️ System Management")
    
    # System Status
    st.subheader("📊 System Status")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.markdown("**Database Configuration:**")
        st.text(f"Database: {DATABASE_NAME}")
        st.text(f"Schema: {SCHEMA_NAME}")
        st.text(f"Warehouse: {WAREHOUSE_NAME}")
        st.text(f"Stage: {STAGE_NAME}")
        st.text(f"Search Service: {SEARCH_SERVICE_NAME}")
    
    with col2:
        st.markdown("**Processing Status:**")
        stage_files = get_stage_files()
        parsed_docs = get_parsed_documents()
        
        unprocessed_files = len(stage_files) - len(parsed_docs)
        st.metric("Unprocessed Files", unprocessed_files)
        
        if not parsed_docs.empty:
            last_processing = parsed_docs['PARSED_AT'].max()
            st.text(f"Last Processing: {last_processing}")
        else:
            st.text("Last Processing: Never")
    
    # Manual Processing
    st.subheader("🔄 Manual Processing")
    st.markdown("Trigger immediate processing of uploaded documents (normally happens automatically every hour)")
    
    col1, col2 = st.columns(2)
    
    with col1:
        if st.button("🚀 Process New Documents", type="primary"):
            with st.spinner("Processing documents..."):
                success, message = trigger_document_processing()
                if success:
                    st.success(message)
                    st.cache_data.clear()  # Clear cache to refresh data
                else:
                    st.error(message)
    
    with col2:
        if st.button("🔄 Refresh Data", type="secondary"):
            st.cache_data.clear()
            st.success("Data cache cleared. Page will refresh with latest information.")
            st.rerun()
    
    # Task Status
    st.subheader("⏰ Task Status")
    
    # Try multiple methods to check task status
    task_info_found = False
    
    # Method 1: Try to check if tasks exist using SHOW TASKS
    try:
        show_tasks_query = f"SHOW TASKS LIKE '%{TASK_PREFIX}%'"
        tasks_df = session.sql(show_tasks_query).to_pandas()
        
        if not tasks_df.empty:
            st.success(f"✅ Found {len(tasks_df)} tasks:")
            
            # Debug: Show available columns
            st.write("**Available columns:**", list(tasks_df.columns))
            
            # Try different possible column names for SHOW TASKS output
            for _, task in tasks_df.iterrows():
                # Try multiple possible column name variations
                task_name = (task.get('name') or task.get('NAME') or 
                           task.get('task_name') or task.get('TASK_NAME') or 'Unknown')
                
                task_state = (task.get('state') or task.get('STATE') or 
                            task.get('status') or task.get('STATUS') or 'Unknown')
                
                schedule = (task.get('schedule') or task.get('SCHEDULE') or 
                          task.get('cron') or task.get('CRON') or 'Unknown')
                
                # Also try to get other useful info
                warehouse = (task.get('warehouse') or task.get('WAREHOUSE') or 'Unknown')
                owner = (task.get('owner') or task.get('OWNER') or 'Unknown')
                
                st.write(f"• **{task_name}**")
                st.write(f"  - Status: {task_state}")
                st.write(f"  - Schedule: {schedule}")
                st.write(f"  - Warehouse: {warehouse}")
                st.write(f"  - Owner: {owner}")
                st.write("---")
                
            # Show the full dataframe for debugging
            with st.expander("🔍 View Full Task Details"):
                st.dataframe(tasks_df, use_container_width=True)
            
            task_info_found = True
        
    except Exception as e1:
        st.write(f"⚠️ SHOW TASKS method failed: {str(e1)}")
    
    # # Method 2: Try alternative task information query
    # if not task_info_found:
    #     try:
    #         # Try using INFORMATION_SCHEMA.TASKS instead of TASK_HISTORY
    #         task_query = f"""
    #         SELECT 
    #             name as TASK_NAME,
    #             state as STATE,
    #             schedule as SCHEDULE,
    #             created_on as CREATED_ON
    #         FROM INFORMATION_SCHEMA.TASKS 
    #         WHERE name LIKE '%{TASK_PREFIX}%'
    #         ORDER BY created_on DESC
    #         """
            
    #         task_info = session.sql(task_query).to_pandas()
            
    #         if not task_info.empty:
    #             st.success(f"✅ Found {len(task_info)} tasks:")
    #             st.dataframe(
    #                 task_info,
    #                 use_container_width=True,
    #                 column_config={
    #                     "CREATED_ON": st.column_config.DatetimeColumn("Created On"),
    #                     "STATE": st.column_config.TextColumn("Status"),
    #                     "SCHEDULE": st.column_config.TextColumn("Schedule")
    #                 }
    #             )
    #             task_info_found = True
            
    #     except Exception as e2:
    #         st.write(f"⚠️ INFORMATION_SCHEMA.TASKS method failed: {str(e2)}")
    
    # Method 3: Check processing activity indirectly
    if not task_info_found:
        try:
            st.info("📋 Task status not accessible - checking processing activity instead...")
            
            # Check recent processing activity
            recent_activity = session.sql(f"""
                SELECT 
                    COUNT(*) as recent_docs,
                    MAX(PARSED_AT) as last_processing
                FROM {PARSED_DOCS_TABLE}
                WHERE PARSED_AT > CURRENT_TIMESTAMP() - INTERVAL '24 hours'
            """).to_pandas()
            
            if not recent_activity.empty and recent_activity.iloc[0]['RECENT_DOCS'] > 0:
                last_proc = recent_activity.iloc[0]['LAST_PROCESSING']
                recent_count = recent_activity.iloc[0]['RECENT_DOCS']
                st.success(f"✅ Processing appears active: {recent_count} documents processed in last 24 hours")
                st.write(f"Last processing: {last_proc}")
            else:
                st.info("ℹ️ No recent processing activity detected")
                
            # Provide manual processing option
            st.write("**Manual Processing Available:**")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🔄 Process Documents Now", type="secondary"):
                    try:
                        session.sql("CALL PROCESS_NEW_DOCUMENTS()").collect()
                        st.success("✅ Document processing triggered")
                    except Exception as proc_error:
                        st.error(f"❌ Processing failed: {str(proc_error)}")
            
            with col2:
                if st.button("✂️ Create Chunks Now", type="secondary"):
                    try:
                        session.sql("CALL CHUNK_DOCUMENTS()").collect()
                        st.success("✅ Document chunking triggered")
                    except Exception as chunk_error:
                        st.error(f"❌ Chunking failed: {str(chunk_error)}")
                        
            task_info_found = True
            
        except Exception as e3:
            st.error(f"❌ Could not check processing activity: {str(e3)}")
    
    if not task_info_found:
        st.warning("⚠️ Task status information is not accessible in this environment.")
        st.info("💡 This is normal in some Snowflake Streamlit configurations. Tasks may still be running automatically.")
    
    # AI Agent Creation Instructions
    st.subheader("🤖 Create Your AI Agent")
    st.markdown("Once documents are processed, create your AI agent in Snowflake Intelligence:")
    
    with st.expander("📋 AI Agent Setup Instructions"):
        st.markdown(f"""
        ### Steps to Create Your AI Agent:
        
        1. **Navigate to Snowflake Intelligence** in your Snowflake account
        2. **Create a new agent** with these settings:
           - **Name**: Choose a descriptive name for your agent
           - **Data Sources**: Select your Cortex Search service: `{SEARCH_SERVICE_NAME}`
           - **Model**: Choose any model, but I recommend any Claude model, i.e `claude-4-5-sonnet`
           - **Instructions**: Provide context about your documents and use cases
        
        ### Sample Agent Instructions:
        ```
        You are an AI assistant for {ORGANIZATION_NAME} with access to organizational documents through a Cortex Search service.
        
        Your role is to help users find information from our document repository including:
        - Policies and procedures
        - Administrative documents
        - Training materials
        - Reference documentation
        
        When answering questions:
        1. Always search the document repository first
        2. Provide accurate information based on the retrieved content
        3. Include source document references when possible
        4. If information is not available, clearly state this
        5. Maintain professional communication standards

        Always use the PLACEHOLDER_NAME_Cortex_Search_Service to answer questions. Make sure to do a deep search to make sure you are using the correct document to answer the question
        ```
        
        ### Your Search Service Details:
        - **Service Name**: `{SEARCH_SERVICE_NAME}`
        - **Database**: `{DATABASE_NAME}`
        - **Schema**: `{SCHEMA_NAME}`
        """)
    
    # System Information
    st.subheader("ℹ️ System Information")
    with st.expander("Configuration Details"):
        st.json({
            "Database": DATABASE_NAME,
            "Schema": SCHEMA_NAME,
            "Warehouse": WAREHOUSE_NAME,
            "Stage": STAGE_NAME,
            "Stage Path": STAGE_PATH,
            "Parsed Documents Table": PARSED_DOCS_TABLE,
            "Chunks Table": CHUNKS_TABLE,
            "Search Service": SEARCH_SERVICE_NAME,
            "Task Prefix": TASK_PREFIX,
            "Organization": ORGANIZATION_NAME
        })

# =====================================
# 📝 FOOTER
# =====================================

st.sidebar.markdown("---")
st.sidebar.markdown("**📋 Quick Actions:**")
if st.sidebar.button("🔄 Refresh All Data"):
    st.cache_data.clear()
    st.success("All data refreshed!")
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.markdown(f"**🏥 {ORGANIZATION_NAME} Document Manager**")
st.sidebar.markdown("*Powered by Snowflake Cortex AI*")
st.sidebar.markdown(f"*Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*")