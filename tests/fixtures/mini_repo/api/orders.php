<?php
$id = $_GET['id'];
$result = mysqli_query($conn, "SELECT * FROM orders WHERE id = " . $id);
echo json_encode(mysqli_fetch_all($result));
