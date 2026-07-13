# IT-391-RL
Used this command to initialize the database:

CREATE TABLE testing(
    words VarChar(100)
);

CREATE TABLE users(
    username varChar(100) unique,
    hashed_password varChar(100)
)
Hashed passwords from bcyrpt are always 60 characters long, so that might be a better number to set it to long term
(I haven't tested it though)

Because passwords are hashed, it's best to create users through the application rather than inserting them in the
database via sql queries manually

Need to change database information to the database you're using in the database.py file

Site URL
https://it-391-rl-543734906855.europe-west1.run.app/
