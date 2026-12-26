SELECT s.tech, s.hour, c.name AS customer
FROM visitline.schedule s
JOIN visitline.customers c ON c.id = s.customer
WHERE s.day = (now() AT TIME ZONE 'Asia/Kolkata')::date + 1
  AND s.status = 'ready'
ORDER BY s.tech, s.hour;
