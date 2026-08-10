# IT-391-RL

Standup instructions:
To stand this website up consider the following steps.

1) create a github repository contaning all files
2) Create a Google Cloud Run project and link the repostiotory
3) Enable psql as an addtional cloud service, initialize the psql database and ensure connectivity between the database and site. 
4) initalize enviromental veraibles 
	DB_NAME
	DB_USER
	DB_PASSWORD
	INSTANCE_CONNECTION_NAME
	GEMINI_API_KEY
5) Create a schedualed task to have a worker vist the route '/tasks/summarize' (reccomend once per 5 mintues)

See SQLINI.txt for commands to initialize the database:

Hashed passwords from bcyrpt are always 60 characters long, so that might be a better number to set it to long term
(I haven't tested it though)

Because passwords are hashed, it's best to create users through the application rather than inserting them in the
database via sql queries manually

Need to change database information to the database you're using in the database.py file

Site URL
https://it-391-rl-543734906855.europe-west1.run.app/

Old and testing files in the /testing folder



======================================================================================
As of Aug 6th Open/Closed/Progress Task Tree::


	V = done , O = open to work on, ~ in progress-ish,

V Site performance and optmization 

V Additional Sources 
V	Build a source database  
V		More RSS sites 
		API calls 
O		(Scholarly sources, X, Reddit/oldreddit, youtube video summaries?, etc) 
V		User submitted sources  
 
V Personalized Dashboard ( Final polishing considerations)
V	Remove "Add New Text Entry" box with title and text, not sure what its for 
V	Remove "your text entries" at the bottom of the page
 
 
V Settings Page 

V Uniform UI ( login.html, register.html, settings.html need work )
V	Dark theme UI (optional extra)
 
V User sentiment ratings 
V	article quality (gold star or trashcan)  
V	user reaction(up/positive, down/negative)  
 
V Articles filters  
V	Time:  past 48 hours, past week,   
~	Impact : good news or bad news  
V	articles keyword tags/filters  
V Store articles locally when their published ( Might need tweaks and improvements but seems in place)
V	This means the source, headline, and AI summary can be stored on the site so- 
V	each article only needs to be summarized by AI one time   
 
v Banner advertisement 
O Subscription options ( free user, paid user)
O	Advertisement Hide 
O	Additional source limits
O	consider limiting user reactions to paid users only to avoid botting
 
Bonus round 
O	Anti-DDoS measures
O	Other Site Security




=============================================================================================
As of Aug 6th Future Improvement sectors:

	V = done , O = open to work on, ~ in progress-ish,

O		(Scholarly sources, X, Reddit/oldreddit, youtube video summaries?, etc) 

v 		Uniform UI ( login.html, register.html, settings.html need work ) 

O		Article Filter: Impact  (good news or bad news)  
 
O 		Subscription options ( free user, paid user)  [user_type field added to sql see sqlini.txt ]
v 			Banner advertisement 
O			Advertisement Hide 
O			Additional source limits
O			consider limiting user reactions to paid users only to avoid botting

O		Anti-DDoS measures 
O			Other Site Security

V 		Cashing, optimization, performance 

O 		Items per page settings (20, 50)
			Index page number:  First | Previous | page 1, (2), 3, 4, ... 7 | Next | Last 