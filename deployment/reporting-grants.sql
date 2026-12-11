-- Optional commercial reporting access. Run as owner after provisioning this NOLOGIN group.
BEGIN;
GRANT USAGE ON SCHEMA public TO piap_reporting;
GRANT SELECT ON public.products, public.markets, public.monthly_sales TO piap_reporting;
COMMIT;
