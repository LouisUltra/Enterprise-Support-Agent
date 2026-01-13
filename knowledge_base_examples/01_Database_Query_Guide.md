# Database Query Guide

> **Note**: This is an example knowledge base file. Customize it for your enterprise database schema.

## Overview

This guide explains how to query your enterprise database safely through the support agent. The agent uses a human-in-the-loop approach for database queries to maintain security.

## Database Schema Examples

### Core Tables

**clients** - Customer/client information
- `client_id` (Primary Key)
- `client_name`
- `client_type` (individual/corporate)
- `registration_date`
- `status` (active/inactive)

**transactions** - Business transactions
- `transaction_id` (Primary Key)
- `client_id` (Foreign Key)
- `transaction_date`
- `transaction_type`
- `amount`
- `status` (pending/completed/cancelled)

**products** - Product catalog
- `product_id` (Primary Key)
- `product_name`
- `category`
- `price`
- `stock_quantity`

**orders** - Customer orders
- `order_id` (Primary Key)
- `client_id` (Foreign Key)
- `order_date`
- `total_amount`
- `status` (pending/processing/shipped/delivered)

## Common Query Patterns

### 1. Check Transaction Status

**Customer Question**: "What's the status of my transaction TX12345?"

**Query Pattern**:
```sql
SELECT transaction_id, transaction_date, status, amount
FROM transactions
WHERE transaction_id = 'TX12345'
```

**Backend Path**: Dashboard → Transactions → Transaction Search

### 2. Find Client Information

**Customer Question**: "Can you look up information for client ABC Corp?"

**Query Pattern**:
```sql
SELECT client_id, client_name, client_type, status, registration_date
FROM clients
WHERE client_name LIKE '%ABC Corp%'
```

**Backend Path**: Dashboard → Clients → Client Management

### 3. Check Order Details

**Customer Question**: "Where is my order ORD-2024-001?"

**Query Pattern**:
```sql
SELECT o.order_id, o.order_date, o.status, o.total_amount,
       c.client_name
FROM orders o
JOIN clients c ON o.client_id = c.client_id
WHERE o.order_id = 'ORD-2024-001'
```

**Backend Path**: Dashboard → Orders → Order Tracking

### 4. Product Availability

**Customer Question**: "Is product PRD-500 in stock?"

**Query Pattern**:
```sql
SELECT product_id, product_name, stock_quantity, price
FROM products
WHERE product_id = 'PRD-500'
```

**Backend Path**: Dashboard → Inventory → Product Search

## Query Guidelines

### Security Rules

1. **Read-Only Access**: All queries must be SELECT statements only
2. **Table Whitelist**: Only query tables listed in `EnterpriseDatabase.ALLOWED_TABLES`
3. **Row Limits**: Results are automatically limited to prevent data dumps
4. **Sensitive Data**: Fields like passwords, tokens, and personal IDs are automatically masked

### Best Practices

1. **Use Specific Identifiers**: Always query with specific IDs or unique identifiers
2. **Limit Result Sets**: Use WHERE clauses to narrow down results
3. **Join Carefully**: Only join tables when necessary for the query
4. **Avoid Wildcards**: Minimize use of `LIKE '%value%'` for performance

## Human-in-the-Loop Process

When a customer asks a question requiring database access:

1. **Agent Analysis**: The agent analyzes the question and determines a query is needed
2. **Query Generation**: The agent generates a SQL query and backend path
3. **Human Request**: The agent sends the query to a human operator for execution
4. **Human Execution**: The human operator executes the query in the backend system
5. **Response Formatting**: The agent formats the results into a customer-friendly response
6. **Human Review**: The human operator reviews the response before sending
7. **Customer Reply**: The approved response is sent to the customer

## Customization Instructions

To adapt this guide for your enterprise:

1. **Update Table Names**: Replace example tables with your actual database tables
2. **Update Column Names**: Modify column names to match your schema
3. **Add Your Queries**: Include common query patterns from your business
4. **Update Backend Paths**: Change navigation paths to match your admin interface
5. **Add Business Rules**: Include any specific business logic or constraints

## Example Scenarios

### Scenario 1: Transaction Inquiry

**Customer**: "Hi, I submitted transaction TX98765 yesterday but haven't received confirmation. Can you check the status?"

**Agent Response** (Mode B - Internal Command):
```
[INTERNAL_COMMAND]

1. Intent: Check transaction status and confirmation
2. SQL Query:
   SELECT transaction_id, transaction_date, status, amount, confirmation_sent
   FROM transactions
   WHERE transaction_id = 'TX98765'
3. Backend Path: Dashboard → Transactions → Transaction Search → Enter TX98765
4. Response Strategy:
   - If status = 'completed' and confirmation_sent = 'Y': Inform customer transaction is complete
   - If status = 'pending': Inform customer transaction is still processing
   - If not found: Ask customer to verify transaction ID
```

### Scenario 2: Order Tracking

**Customer**: "My order ORD-2024-100 was supposed to arrive today. Where is it?"

**Agent Response** (Mode B - Internal Command):
```
[INTERNAL_COMMAND]

1. Intent: Track order delivery status
2. SQL Query:
   SELECT o.order_id, o.status, d.delivery_date, d.tracking_number, d.carrier
   FROM orders o
   LEFT JOIN deliveries d ON o.order_id = d.order_id
   WHERE o.order_id = 'ORD-2024-100'
3. Backend Path: Dashboard → Orders → Order Tracking → Enter ORD-2024-100
4. Response Strategy:
   - If delivered: Provide delivery date and confirmation
   - If in transit: Provide tracking number and estimated delivery
   - If delayed: Apologize and provide updated estimate
```

## Troubleshooting

### Common Issues

**Issue**: "Table not in allowed list"
- **Solution**: Add the table name to `ALLOWED_TABLES` in `enterprise_query.py`

**Issue**: "Query returns no results"
- **Solution**: Verify the ID/identifier is correct, check for typos

**Issue**: "Sensitive data masked"
- **Solution**: This is intentional for security. Provide only necessary information to customers

**Issue**: "Query timeout"
- **Solution**: Simplify the query, add more specific WHERE clauses

## Additional Resources

- Database Schema Documentation: [Link to your schema docs]
- Backend Admin Guide: [Link to admin guide]
- Security Policies: [Link to security policies]
- Escalation Procedures: [Link to escalation guide]
