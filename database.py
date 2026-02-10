import mysql.connector

db = mysql.connector.connect(
    host = 'localhost',
    user = 'root',
    password = 'Sathya@Sai5326',
    database = 'ecommerce'
)
cursor = db.cursor()