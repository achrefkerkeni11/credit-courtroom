CREATE CONSTRAINT account_id IF NOT EXISTS
FOR (a:Account) REQUIRE a.id IS UNIQUE;

CREATE CONSTRAINT card_id IF NOT EXISTS
FOR (c:Card) REQUIRE c.id IS UNIQUE;

CREATE CONSTRAINT device_id IF NOT EXISTS
FOR (d:Device) REQUIRE d.id IS UNIQUE;

CREATE CONSTRAINT ip_value IF NOT EXISTS
FOR (i:IP) REQUIRE i.value IS UNIQUE;

CREATE CONSTRAINT merchant_id IF NOT EXISTS
FOR (m:Merchant) REQUIRE m.id IS UNIQUE;

CREATE CONSTRAINT tx_id IF NOT EXISTS
FOR (t:Transaction) REQUIRE t.id IS UNIQUE;

CREATE INDEX tx_fraud_label IF NOT EXISTS
FOR (t:Transaction) ON (t.fraud_label);

CREATE INDEX tx_datetime IF NOT EXISTS
FOR (t:Transaction) ON (t.datetime);

CREATE INDEX merchant_mcc_group IF NOT EXISTS
FOR (m:Merchant) ON (m.mcc_group);
