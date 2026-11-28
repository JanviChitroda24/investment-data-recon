use role accountadmin;

create warehouse if not exists RECON_WH
  warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true;
create resource monitor if not exists RECON_RM
  with credit_quota = 20 triggers on 90 percent do suspend;
alter warehouse RECON_WH set resource_monitor = RECON_RM;

create database if not exists RECON_DB;
create role if not exists RECON_ROLE;
grant usage on warehouse RECON_WH to role RECON_ROLE;
grant ownership on database RECON_DB to role RECON_ROLE;

create user if not exists RECON_SVC
  type = service
  default_role = RECON_ROLE
  default_warehouse = RECON_WH
  rsa_public_key = '<RSA_PUBLIC_KEY>';
grant role RECON_ROLE to user RECON_SVC;

grant role RECON_ROLE to role SYSADMIN;

--verify
desc user RECON_SVC;