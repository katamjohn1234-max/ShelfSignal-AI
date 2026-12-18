create schema if not exists shelf;
set search_path to shelf,public;
create table if not exists settings(store text primary key, early int default 30, soon int default 15, urgent int default 7, check(early>soon and soon>urgent and urgent>0));
create table if not exists audits(store text, sku text, day date, rank int, risk double precision, details jsonb, updated timestamptz default now(), primary key(store,sku,day));
create table if not exists stock_batches(
 id serial primary key, store text, sku text, batch text, supplier text, made date not null, received date not null, expiry date not null,
 qty int check(qty>0), available int check(available between 0 and qty), cost numeric(12,2), price numeric(12,2), demo boolean default false,
 check(made<=received and received<expiry),unique(store,sku,batch));
create table if not exists expiry_alerts(id serial primary key, stock int references stock_batches, threshold int, state text default 'New', created timestamptz default now(),unique(stock,threshold));
create table if not exists inventory_adjustments(stock int references stock_batches, removed int, operator text, approved timestamptz default now());
create or replace function shelf.operate(s text, p jsonb) returns jsonb language plpgsql set search_path=shelf,pg_catalog as $$
declare
 t date := (now() at time zone 'Asia/Kolkata')::date;
 op text := p->>'op';
 k int := (p->>'id')::int;
 n int := (p->>'removed')::int;
 cfg settings;
begin
 insert into settings(store) values(s) on conflict do nothing;
 select * into cfg from settings where store=s for update;
 if op='audit' then
  if (select count(*) from audits where store=s and day=(p->>'day')::date and sku<>p->>'sku')>=20 then raise exception 'Daily limit'; end if;
  insert into audits values(s,p->>'sku',(p->>'day')::date,(p->>'rank')::int,(p->>'risk')::float,p,now())
  on conflict(store,sku,day) do update set details=p,updated=now();
 elsif op='batch' then
  if (p->>'received')::date>t then raise exception 'Future receipt'; end if;
  insert into stock_batches(store,sku,batch,supplier,made,received,expiry,qty,available,cost,price)
  values(s,p->>'sku',upper(p->>'batch'),p->>'supplier',(p->>'made')::date,(p->>'received')::date,(p->>'expiry')::date,(p->>'qty')::int,(p->>'available')::int,(p->>'cost')::numeric,(p->>'price')::numeric);
 elsif op='demo' then
  insert into stock_batches(store,sku,batch,supplier,made,received,expiry,qty,available,cost,price,demo)
  select s,p->>'sku','DEMO-'||t||'-'||d,'Synthetic demo',t-20,t-10,t+d,20,12,10,15,true from unnest(array[-1,0,cfg.urgent,cfg.soon,cfg.early,cfg.early+5]) as d on conflict do nothing;
 elsif op='limits' then
  update settings set early=(p->>'early')::int,soon=(p->>'soon')::int,urgent=(p->>'urgent')::int where store=s returning * into cfg;
 elsif op='adjust' then
  update stock_batches set available=available-n where id=k and store=s and expiry<=t and n>0 and available>=n;
  if not found then raise exception 'Invalid quantity'; end if;
  insert into inventory_adjustments values(k,n,p->>'operator',now());
  update expiry_alerts set state='Resolved' where stock=k and exists(select from stock_batches where id=k and available=0);
 elsif op='alert' then
  update expiry_alerts set state=p->>'state' where id=k and state<>'Resolved' and stock in (select id from stock_batches where store=s);
 end if;
 insert into expiry_alerts(stock,threshold)
 select id,case when expiry<=t then 0 when expiry-t<=cfg.urgent then cfg.urgent when expiry-t<=cfg.soon then cfg.soon else cfg.early end
 from stock_batches where store=s and available>0 and expiry-t<=cfg.early on conflict do nothing;
 return jsonb_build_object('today',t,'cfg',cfg,
 'logs',coalesce((select jsonb_agg(details||jsonb_build_object('updated',updated) order by updated desc) from audits where store=s),'[]'),
 'batches',coalesce((select jsonb_agg(to_jsonb(b)||jsonb_build_object('days',expiry-t,'sellable',case when expiry<=t or demo then 0 else available end,'alert',a.id,'state',a.state) order by expiry,b.id)
 from stock_batches b left join expiry_alerts a on a.stock=b.id and threshold=case when expiry<=t then 0 when expiry-t<=cfg.urgent then cfg.urgent when expiry-t<=cfg.soon then cfg.soon when expiry-t<=cfg.early then cfg.early end where store=s),'[]'),
 'adjustments',coalesce((select jsonb_agg(to_jsonb(i)||jsonb_build_object('sku',sku,'batch',batch,'demo',demo) order by approved desc) from inventory_adjustments i join stock_batches b on b.id=i.stock where store=s),'[]'));
end $$;
revoke all on schema shelf from public;
revoke all on function shelf.operate(text,jsonb) from public;
