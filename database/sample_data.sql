USE querymind_sales;
START TRANSACTION;
INSERT INTO customers VALUES
(1,'Aarav Sharma','Mumbai','2025-01-01'),(2,'Priya Patel','Pune','2025-01-05'),
(3,'Rahul Verma','Delhi','2025-01-10'),(4,'Sneha Joshi','Mumbai','2025-01-15'),
(5,'Rohan Mehta','Bangalore','2025-02-01'),(6,'Ananya Singh','Mumbai','2025-02-05'),
(7,'Karan Gupta','Indore','2025-02-10'),(8,'Neha Deshmukh','Pune','2025-02-15');
INSERT INTO products VALUES
(1,'Laptop','Electronics',55000),(2,'Smartphone','Electronics',25000),
(3,'Headphones','Accessories',2000),(4,'Keyboard','Accessories',1500),
(5,'Office Chair','Furniture',9000),(6,'Monitor','Electronics',14000);
INSERT INTO orders VALUES
(101,1,'2025-03-05','Completed'),(102,2,'2025-03-10','Completed'),
(103,3,'2025-03-12','Completed'),(104,4,'2025-03-20','Completed'),
(105,5,'2025-04-01','Completed'),(106,6,'2025-04-08','Completed'),
(107,1,'2025-04-15','Completed'),(108,7,'2025-04-20','Pending'),
(109,8,'2025-05-02','Completed'),(110,4,'2025-05-12','Completed'),
(111,6,'2025-05-18','Completed'),(112,2,'2025-05-25','Cancelled');
INSERT INTO order_items(order_id,product_id,quantity,unit_price) VALUES
(101,1,1,55000),(101,3,2,2000),(102,2,1,25000),(103,6,2,14000),
(104,1,1,55000),(104,4,1,1500),(105,5,2,9000),(106,2,2,25000),
(107,6,1,14000),(107,3,1,2000),(108,4,3,1500),(109,5,1,9000),
(110,2,1,25000),(110,3,2,2000),(111,1,1,55000),(112,6,1,14000);
COMMIT;
