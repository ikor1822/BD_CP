BEGIN;
CALL proc_register_payment(1, 1500.00, 'cash', FALSE);

ROLLBACK;