# Document-Analysis-Demo

# Cortex-Search-Demo


The Notebook


Step 1 is to import the notebook, and run each cell by cell. You'll need to add a package or two in the top right 'packages' section. Don't forget to replace the variables to account for your environment! For example, Database_name, schema_name, warehouse_name, stage_name need to be replaced in cell 2.

There are brief comments and notes describing what each section does. First couple cells include sections for background database set up/config, create tables for the parsed document info, and functions and tasks to load, parse, chunk documents. No need to change any code here, they should work as is! You'll notice the 'HistoricalLoad' cell that does a historical load/process, so any pre-existing documents in the stage get loaded. The final piece is the cortex search service, note that this cell may take a while, depending on # of documents and warehouse size. 

That's it! The one-time set up is now complete. Now we can get to the fun part...


The Streamlit App


Create a new Streamlit app, and copy paste the streamlit-app.py code in there. That's it! Your app is now ready.

Document Upload Tab: Used for users to come in and drop new files that they want be able to query. You can drop the sample docs I shared in there to test, and I recommend trying them on some of your own contracts too! Alternatively, manually add them to the stage via the Snowsight UI. 

Document Overview Tab: Used to verify what files have been added to the stage, and which ones have been parsed so far. 

System Management Tab: Here there is a button to Process New Documents Manually, in case you don't want to wait for the 1 hour automatic refresh that we configured in the set up. I'd click this after your first batch of uploads. Towards the bottom of this tab you'll see 'AI Agent Set up Instructions', which you can use to create your agent which will interact with the users and data.


The Agent


Go to AI & ML -> Agents -> Create Agent. Location is up to you. Then under orchestration instructions, paste the sample instructions I shared. Lastly, go to Tools -> Cortex Search to add the Search Service we created earlier. Choose your orchestration model, I find Claude to be the best value of cost and performance. Now we have an AI Agent that is connected to an LLM and has access to all our documents!

Go to Snowflake Intelligence and select the agent we created, and ask away! For example: "What is the invoice date and invoice terms for Guac N Roll?", or some more complex questions such as 'Summarize the impact of autonomous vehicles to the economy by 2030." 

