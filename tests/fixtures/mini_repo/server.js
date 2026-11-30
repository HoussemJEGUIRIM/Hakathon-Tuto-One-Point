const express = require('express');
const cors = require('cors');
const mysql = require('mysql');

const app = express();
app.use(cors());

const db = mysql.createConnection({ host: 'localhost', user: 'root', password: 'root' });

app.get('/products', (req, res) => {
  const sql = "SELECT * FROM products WHERE name = '" + req.query.name + "'";
  db.query(sql, (err, rows) => res.json(rows));
});

app.listen(3000, () => console.log('debug mode on'));
