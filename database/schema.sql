CREATE DATABASE IF NOT EXISTS querymind_app CHARACTER SET utf8mb4;
CREATE DATABASE IF NOT EXISTS querymind_sales CHARACTER SET utf8mb4;
USE querymind_sales;
CREATE TABLE IF NOT EXISTS customers (
 customer_id INT AUTO_INCREMENT PRIMARY KEY,
 customer_name VARCHAR(100) NOT NULL,
 city VARCHAR(100) NOT NULL,
 signup_date DATE NOT NULL,
 INDEX idx_customer_city (city)
);
CREATE TABLE IF NOT EXISTS products (
 product_id INT AUTO_INCREMENT PRIMARY KEY,
 product_name VARCHAR(150) NOT NULL,
 category VARCHAR(100) NOT NULL,
 unit_price DECIMAL(12,2) NOT NULL CHECK (unit_price >= 0)
);
CREATE TABLE IF NOT EXISTS orders (
 order_id INT AUTO_INCREMENT PRIMARY KEY,
 customer_id INT NOT NULL,
 order_date DATE NOT NULL,
 status ENUM('Completed','Pending','Cancelled') NOT NULL DEFAULT 'Pending',
 FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
 INDEX idx_order_date (order_date)
);
CREATE TABLE IF NOT EXISTS order_items (
 order_item_id INT AUTO_INCREMENT PRIMARY KEY,
 order_id INT NOT NULL,
 product_id INT NOT NULL,
 quantity INT NOT NULL CHECK (quantity > 0),
 unit_price DECIMAL(12,2) NOT NULL CHECK (unit_price >= 0),
 FOREIGN KEY (order_id) REFERENCES orders(order_id),
 FOREIGN KEY (product_id) REFERENCES products(product_id)
);
