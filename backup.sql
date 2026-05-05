--
-- PostgreSQL database dump
--

-- Dumped from database version 16.10
-- Dumped by pg_dump version 17.5

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: accounts; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.accounts (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    name text NOT NULL,
    operator_key_enc text NOT NULL,
    trading_key_enc text NOT NULL,
    party_address text,
    paused boolean DEFAULT false NOT NULL,
    status text DEFAULT 'unknown'::text NOT NULL,
    status_message text,
    swaps_today integer DEFAULT 0 NOT NULL,
    total_swaps integer DEFAULT 0 NOT NULL,
    swaps_today_date text,
    balance_usdcx numeric(40,18) DEFAULT '0'::numeric NOT NULL,
    balance_cc numeric(40,18) DEFAULT '0'::numeric NOT NULL,
    balance_cbtc numeric(40,18) DEFAULT '0'::numeric NOT NULL,
    opening_cc_today numeric(40,18),
    opening_cc_date text,
    position_usdcx_spent numeric(40,18) DEFAULT '0'::numeric NOT NULL,
    position_cbtc_held numeric(40,18) DEFAULT '0'::numeric NOT NULL,
    last_checked_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.accounts OWNER TO postgres;

--
-- Name: activity; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.activity (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    account_id uuid,
    account_name text,
    level text NOT NULL,
    message text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.activity OWNER TO postgres;

--
-- Name: bot_settings; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.bot_settings (
    id text DEFAULT 'singleton'::text NOT NULL,
    max_trades_per_day integer DEFAULT 30 NOT NULL,
    swap_mode text DEFAULT 'USDCx_CBTC_BACK_AND_FORTH'::text NOT NULL,
    poll_interval_sec numeric(10,3) DEFAULT '3'::numeric NOT NULL,
    take_profit_pct numeric(12,6) DEFAULT '0'::numeric NOT NULL,
    stop_loss_pct numeric(12,6) DEFAULT '0'::numeric NOT NULL,
    daily_drawdown_limit_cc numeric(20,6) DEFAULT '0'::numeric NOT NULL,
    max_cc_per_trade numeric(20,6) DEFAULT '0'::numeric NOT NULL,
    gas_reserved_cc numeric(20,6) DEFAULT 1.0 NOT NULL,
    max_canton_gas_fee_cc numeric(20,6) DEFAULT 0.24 NOT NULL,
    fee_watch_interval_sec numeric(10,3) DEFAULT '3'::numeric NOT NULL,
    random_delay_min_sec numeric(10,3) DEFAULT '60'::numeric NOT NULL,
    random_delay_max_sec numeric(10,3) DEFAULT '300'::numeric NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    max_slippage_pct numeric(8,6) DEFAULT 0.02 NOT NULL
);


ALTER TABLE public.bot_settings OWNER TO postgres;

--
-- Name: bot_state; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.bot_state (
    id text DEFAULT 'singleton'::text NOT NULL,
    running boolean DEFAULT true NOT NULL,
    started_at timestamp with time zone,
    current_gas_fee_cc numeric(20,6),
    last_swap_at timestamp with time zone,
    last_worker_heartbeat_at timestamp with time zone,
    total_swaps_all_time integer DEFAULT 0 NOT NULL,
    swaps_today_count integer DEFAULT 0 NOT NULL,
    swaps_today_date text,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    total_swaps_deferred_all_time integer DEFAULT 0 NOT NULL,
    swaps_deferred_today_count integer DEFAULT 0 NOT NULL,
    swaps_deferred_today_date text
);


ALTER TABLE public.bot_state OWNER TO postgres;

--
-- Name: swaps; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.swaps (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    account_id uuid NOT NULL,
    account_name text NOT NULL,
    leg text NOT NULL,
    status text NOT NULL,
    sell_amount numeric(40,18),
    received_amount numeric(40,18),
    gas_fee_cc numeric(20,6),
    error text,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);


ALTER TABLE public.swaps OWNER TO postgres;

--
-- Data for Name: accounts; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.accounts (id, name, operator_key_enc, trading_key_enc, party_address, paused, status, status_message, swaps_today, total_swaps, swaps_today_date, balance_usdcx, balance_cc, balance_cbtc, opening_cc_today, opening_cc_date, position_usdcx_spent, position_cbtc_held, last_checked_at, created_at) FROM stdin;
84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	hhebssoyysPr3mYd:f7kQLs98d4ma9CV1nAAhRg==:CcCsTi7pxBFTapw1Il1OHQnKSBftdlfPdhglDDizwPcCxfdPmtqN4tMKOxL80l9sjIOKbpmm+YfR4NjiZ2MH1g==	heArbCiLVbpE0Ncz:Vv9ewXsjXbYJ0titeW4L7A==:1WaqP1vzyMiM1oACEk4AJ9Gr/dCy9ICwscjmqDG0Jd/TbXZkrDOgP7wdRQBfswKXD/oUOmM8XyPzb1DbcANi1Q==	\N	f	ok	\N	0	3	2026-05-01	0.000000000000000000	1.544794612200000000	0.000023400800000000	1.544794612200000000	2026-05-01	0.000000000000000000	0.000000000000000000	2026-05-01 03:00:41.722+00	2026-04-27 16:34:46.184931+00
\.


--
-- Data for Name: activity; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.activity (id, account_id, account_name, level, message, created_at) FROM stdin;
c4e71a68-2dc9-4572-ac0b-a49748d75b22	\N	\N	info	Gas fee 0.7342 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:04.264614+00
89129e2a-632e-4df3-ab10-38f3ff178911	\N	\N	info	Gas fee 0.7474 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:40.853016+00
0c43a8c9-41bb-4d98-b71a-80ec6c923b68	\N	\N	info	Gas fee 0.7691 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:17.373713+00
3135416e-49aa-4c96-ae2f-6515a3eeb4b4	\N	\N	info	Gas fee 0.8024 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:29.458328+00
f7efabb5-5ff1-492c-8c1d-fe81c2805210	\N	\N	info	Gas fee 0.8291 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:05.872153+00
9da1410b-5348-4c30-a083-a35e7a83c1e0	\N	\N	info	Gas fee 0.8219 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:42.354173+00
1852bb5e-2342-4e11-826b-e3b3f128b288	\N	\N	info	Gas fee 0.8556 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:54.519604+00
c87e163e-79f1-4606-9b33-c2e1954db39b	\N	\N	info	Gas fee 0.8541 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:31.043887+00
ee6f622a-3ae6-4a0e-bfc4-9b38464a436e	\N	\N	info	Gas fee 0.8600 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:07.449672+00
1f35fd70-968a-40a3-ad2f-6badaf85eca0	\N	\N	info	Gas fee 0.8559 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:19.629206+00
9ec20336-99b2-4438-80a4-75c616d9f803	\N	\N	info	Gas fee 0.8783 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:06.720477+00
261d6f5a-51c6-4958-93d2-2680e4749af1	\N	\N	info	Gas fee 0.8793 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:31.077809+00
e4c50d0e-df2e-43a1-9011-6c9ef5c36415	\N	\N	info	Gas fee 0.8622 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:07.607048+00
7e9cc1d6-f3af-41cb-b2fe-1ddbb554226a	\N	\N	info	Gas fee 0.8622 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:19.715903+00
3960b5ef-decd-42c7-80d3-2a076cbc0d0f	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:56.257163+00
e979a7da-a385-4774-aeb8-b2c0b4cebe60	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:09.326697+00
8c8ef9d1-32ee-437c-bd5e-118dde471111	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:58.139715+00
01916b92-37e9-432e-93e9-960874bbb14f	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:10.303423+00
f98f6243-f166-4c7e-bb07-a06cdb1e671b	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:59.178272+00
c0e84ab0-02f2-4bb9-8e3a-ab440253df04	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:29.69317+00
6c26f359-9165-4d08-9850-4296c07962cb	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:18.472545+00
b21c4c5b-4af2-4ad3-9418-0031d1803686	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:54.999945+00
be7df7f0-220c-4159-98cd-0f5e04b9d82c	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:43.680954+00
59873028-8f49-4033-a240-62ad6b12b1f8	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:44.76756+00
fbf82407-a97d-4876-859b-ecf6a3b187e1	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:34:21.261893+00
63cd1135-4e54-4f93-ba95-bc391ad98fd1	\N	\N	info	Gas fee 0.5907 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:55:59.093522+00
515abe38-40ef-4a4a-b296-21202a117614	\N	\N	info	Gas fee 0.4075 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:56:35.841303+00
3d2956ed-43e0-420f-a963-2f0670027346	\N	\N	info	Gas fee 0.4290 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:57:24.497494+00
2ba29494-e3a1-41c5-b3de-80f58c351d0a	\N	\N	info	Gas fee 0.4034 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:57:48.936464+00
f552ee8b-8223-436a-a71d-715fa4ec0232	\N	\N	info	Gas fee 0.4032 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:58:14.120494+00
45f78ecb-3863-4fff-b9cc-064298ad255e	\N	\N	info	Gas fee 0.4130 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:58:38.53682+00
6771080a-fbf2-4fd5-9c18-0cad73ec7802	\N	\N	info	Gas fee 1.0779 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:59:34.392348+00
73460f1e-a30e-4f46-bdcb-41326e199215	\N	\N	info	Gas fee 0.8981 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:00:11.259798+00
fd62b9cf-f81c-4752-b613-b2383231f2ad	\N	\N	info	Gas fee 0.4917 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:01:00.033799+00
313131a8-5557-4f7c-b50c-ad07536fb65d	\N	\N	info	Gas fee 0.4200 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:01:12.207172+00
169bf78c-9799-4158-b6b9-49eb56efeae3	\N	\N	info	Gas fee 0.4041 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:02:00.797602+00
2344b89f-b439-4eed-9cf9-68ae891a4b88	\N	\N	info	Gas fee 0.3873 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:02:37.265099+00
02114d7b-d231-4d9c-a4b1-bf9524026b83	\N	\N	info	Gas fee 0.4632 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:03:14.132016+00
0c2a523b-de49-4f8a-869a-0fbcd8c0f7b1	\N	\N	info	Gas fee 0.4236 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:03:38.495467+00
4184cd34-893b-488c-bd3a-89284605cd1e	\N	\N	info	Gas fee 0.4038 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:04:27.169751+00
b96ecc64-6c31-418f-a2e3-65aae5195533	\N	\N	info	Gas fee 0.4428 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:05:15.894523+00
d9f8abe1-cdef-4d82-9d15-c38e1740ec1e	\N	\N	info	Gas fee 0.4456 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:05:52.268388+00
8cc89767-93d8-48f3-9cee-00dd80027ed9	\N	\N	info	Gas fee 0.8534 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:35:34.032279+00
74ace3e1-896c-4a03-9530-8e7357ce978b	\N	\N	info	Gas fee 0.8534 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:35:44.347061+00
8fb6c020-2ffd-4d31-a6b3-a041c8cd4c92	\N	\N	info	Gas fee 1.2355 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:37:33.062792+00
26548bd2-2eab-4a07-b95d-be2a37fff200	\N	\N	info	Gas fee 0.6553 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:39:24.887649+00
8cbdc6e6-3443-4578-8294-ce398815175d	\N	\N	info	Gas fee 0.4633 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:39:36.003142+00
0936d79d-fb3b-4bdb-b192-1b655525f551	\N	\N	info	Gas fee 0.4153 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:39:48.460723+00
760ce1c7-ac6d-408e-ba1a-c4b6d05499ea	\N	\N	info	Gas fee 0.4249 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:40:00.059074+00
8de0656a-46c2-4fb7-8383-e467daad4271	\N	\N	info	Gas fee 0.4658 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:40:21.4919+00
81654fc0-dfd3-413d-a027-5806d28ee789	\N	\N	info	Gas fee 0.9513 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:40:35.503625+00
35f5c24e-b659-4f41-84c6-d6998cce5243	\N	\N	info	Gas fee 0.9330 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:40:59.690994+00
2de4243b-c1ab-4b6b-ace0-25a3a35fa049	\N	\N	info	Gas fee 0.7679 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:41:39.901747+00
61054fc4-e691-49ee-8234-0d9b596ea889	\N	\N	info	Gas fee 1.0943 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:42:19.491524+00
76bcee82-075c-4655-a048-962db446fccf	\N	\N	info	Gas fee 0.4022 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:42:45.075641+00
25dff823-1256-47f9-b85d-0b1e262eef7b	\N	\N	info	Gas fee 0.7181 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:43:45.934922+00
57b36ec7-6b56-4962-a720-d6701ab9bdb4	\N	\N	info	Gas fee 0.6825 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:43:56.290489+00
40a2c180-9c8c-477c-a59a-fca664841a5b	\N	\N	info	Gas fee 0.6445 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:44:07.560674+00
550495d0-71b5-41f8-a809-e5df0afeeb3c	\N	\N	info	Gas fee 0.5620 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:45:05.542554+00
14a31b75-27b5-45e6-a8b0-6c1029008aba	\N	\N	info	Gas fee 0.6252 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:45:30.333516+00
8066c681-620f-4ebe-80f6-75511691e995	\N	\N	info	Gas fee 0.6455 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:46:49.564249+00
16dabf70-ff10-4236-aad8-ab226bbef9c4	\N	\N	info	Gas fee 0.5040 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:49:16.425513+00
f7c5bfef-3e9a-41c2-b68b-1dd76e6fc316	\N	\N	info	Gas fee 1.0452 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:50:17.224533+00
9c0e716c-3283-42d8-a9f3-ff2ff5ff99a2	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:51:26.378081+00
6601c7b3-2c29-4782-a28e-dd011b8bab02	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:53:03.601238+00
1c1b462e-2602-4619-8feb-3ec074d1d108	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:53:52.161862+00
0a7a3acb-d931-418f-9898-79f5eca29e54	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:55:38.336525+00
5ea6015f-c1c0-44b1-ae71-402a689032cf	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:56:28.885308+00
9572191e-4631-43d7-bbf7-a96328c3c00b	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:56:39.31894+00
e2575771-d899-4e2a-90dc-b6c20e1dceaa	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:57:28.475999+00
48e3b5a6-e767-4a1b-97b7-9884b59989b3	\N	\N	info	Gas fee 0.6893 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:09.658541+00
92e2c825-8fe1-4a01-84d0-49066b49ffac	\N	\N	info	Gas fee 0.7342 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:10.578852+00
311328df-fea4-44ab-93c5-31c6701e13d8	\N	\N	info	Gas fee 0.7484 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:46.904813+00
af8c096b-3db0-4d6c-bb3b-48dfa3473239	\N	\N	info	Gas fee 0.7599 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:11.255528+00
92f90854-1029-4460-ba3b-db78a2b4903d	\N	\N	info	Gas fee 0.8027 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:35.532069+00
be2f6811-891e-4df7-a0bc-95f7ed4382bf	\N	\N	info	Gas fee 0.7945 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:59.818903+00
8fdc6aee-481a-4e8e-ad9a-4942409007a4	\N	\N	info	Gas fee 0.8219 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:36.337183+00
f4cf9d33-abb4-4e19-9e9b-8c76e68397d8	\N	\N	info	Gas fee 0.8519 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:00.565323+00
49a60f61-0345-431a-b7de-96da703c0db0	\N	\N	info	Gas fee 0.8332 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:49.182205+00
5a94896d-767f-4bab-bc46-f886d8d0b957	\N	\N	info	Gas fee 0.8559 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:13.507494+00
c39563a2-6b6d-421d-951a-86374e74e203	\N	\N	info	Gas fee 0.8783 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:12.802144+00
44022c50-1cc6-40d2-b42c-e4c140821901	\N	\N	info	Gas fee 0.8793 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:24.990641+00
91c54950-4bc3-449a-bec2-cc835b64bcdb	\N	\N	info	Gas fee 0.8532 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:01.530014+00
14311fab-932b-42ce-9723-6b08e0ca59e2	\N	\N	info	Gas fee 0.8706 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:25.857406+00
f0536798-bc1b-493e-80e0-cf87f08ca296	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:14.48205+00
25dac14c-be24-40ae-be1a-5e163f421974	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:38.92677+00
4e7fa76e-3007-4123-bf50-660e08c483cd	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:27.772546+00
4f918347-d89d-4ce6-b4b3-dd287792525a	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:39.951496+00
b80a28ab-ccb4-4a1f-b117-57ddcff2a67e	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:28.722069+00
afba7a6f-f330-4de8-be99-d5841dcf5bd7	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:35.78555+00
5198532f-dd12-4e27-b5ea-0dd1b1b18cd2	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:24.509718+00
2be4d569-de24-4c8c-9619-8e6ecba6e84f	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:01.044677+00
f40d63f3-5df0-43c5-be33-6a397d7deaa6	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:49.733273+00
463453d8-1c48-4e66-8a4d-ceb9bdca1b09	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:26.329347+00
4b943d77-f06f-46e9-b934-9ecda83fe882	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:50.736114+00
124300b4-cef2-493e-ade7-653b513d3cba	\N	\N	info	Gas fee 0.6249 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:47:00.807587+00
be48e52d-fb88-4a43-a772-c4538a68a74b	\N	\N	info	Gas fee 1.0437 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:49:53.791302+00
8976e53d-7883-4d39-8384-4c08c0a8f327	\N	\N	info	Gas fee 1.0437 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:50:04.337318+00
bf41e1c7-9488-4cde-9ccc-3137001bff34	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:50:53.752715+00
9029ac14-e3d7-4060-92ac-205274979f02	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:51:04.07472+00
ba6f230b-8874-4722-b999-f72d4483c575	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:51:38.906523+00
09a872a8-c169-4a1c-85c5-8cb59d115d10	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:52:04.38569+00
274246bf-4e3b-43e8-b980-e4cd6ac0438d	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:52:16.929054+00
6b1937b7-ac70-4893-9978-3a683e22a2c1	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:52:28.777399+00
273a5b0b-01cd-42c7-9671-b197a864b937	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:52:39.85691+00
ce178c0a-9ea0-4bde-adb0-d3a23fab4558	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:52:52.768857+00
3d58de63-b1f3-441b-9ec3-df6cbfce0427	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:53:15.111892+00
b79cc631-b130-4c41-9b27-007f90fdf4fd	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:53:40.087593+00
619d2b3f-7300-4ce8-9f0a-e8b9fbc956ab	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:54:02.918943+00
a42cf7ce-b3bd-4c85-a1b6-8e891e59a036	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:54:14.450289+00
5a94a63d-c00f-484f-a5f3-c9107d438652	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:54:39.057933+00
a954fb72-32a1-4784-b246-a8218faadd8d	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:54:49.336922+00
1a019c0b-b761-4076-92cb-4cfe4c234b57	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:55:25.582969+00
90d4287e-8a82-4c7f-abd5-4513c19a7582	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:56:18.736603+00
e6d56e0d-79aa-4d8f-a108-b917521585da	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:56:55.104281+00
635f2137-fb77-4ed2-b515-cdf99d2b4cf9	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:57:06.080009+00
55f1c7d2-cb06-4dd2-81fd-ecc6686b4351	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:58:51.589877+00
88da942b-17d2-4496-8ac0-b25e80fb8ef2	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:59:03.453121+00
4e35ff47-bc9e-4a07-94d6-f55baffffeb4	\N	\N	info	Gas fee 0.4020 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 03:00:32.988069+00
1bd554c3-bdc2-46e2-b480-e5776028bf5e	\N	\N	info	Gas fee 0.7162 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:15.751048+00
26479cee-c795-4e82-9ba6-9ceb489ad830	\N	\N	info	Gas fee 0.7445 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:16.574842+00
193f9007-bd77-43f8-b4d6-0236b7291dc4	\N	\N	info	Gas fee 0.7484 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:52.946323+00
c5f1dd21-a8f2-4cf2-868a-fd49d78e1256	\N	\N	info	Gas fee 0.7945 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:53.761172+00
22b72a69-b8f0-421a-8f42-bbfad63abeb2	\N	\N	info	Gas fee 0.8184 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:30.178177+00
cf92a6d4-437c-48fb-8f50-1daa4600f1e4	\N	\N	info	Gas fee 0.8572 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:18.875706+00
8ab4da33-b076-4ac0-a23b-f7e68bfdde23	\N	\N	info	Gas fee 1.3700 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:31.780137+00
092cbb39-9816-4402-bce3-fe37d9afd615	\N	\N	info	Gas fee 0.8498 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:56.109042+00
37e4d082-1d80-4a2a-8d07-b77248371a57	\N	\N	info	Gas fee 0.8513 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:18.927567+00
85af8986-3ebb-43f9-a28a-6cc8ab72bb22	\N	\N	info	Gas fee 0.8734 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:55.449725+00
f1006ea6-3b4f-4e82-a300-2a6f428d798b	\N	\N	info	Gas fee 0.8752 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:44.138882+00
770c339c-bc03-45c1-ac89-e74b76b12c03	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:20.568641+00
43358274-a565-4e02-bfd3-170b9c0b39e1	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:32.845909+00
badfa6b3-06c0-4f09-af62-ce769e7d24a9	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:44.955194+00
34f19a42-4fce-4d95-9cb4-e4ec1b1bd63a	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:21.464769+00
4c5909e1-1ec0-40ab-8260-6b0808eb6ec9	\N	\N	info	Gas fee 0.9110 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:46.037126+00
f75bda1d-8a31-40ac-a952-7b626adf91b4	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:34.761342+00
79e58a96-a747-4e14-a6aa-6691dcca5775	\N	\N	info	Gas fee 0.6152 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:47:10.878996+00
b64787c0-0ec5-4001-95ef-c39657ee2009	\N	\N	info	Gas fee 0.5943 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:47:23.378998+00
9409bd85-b89b-4531-9f36-903fe004a879	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:57:39.582859+00
87660c3e-1c27-4415-af13-079e28a31936	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:58:03.01245+00
1278ea25-ba0f-4a47-9dff-4d5d5999da36	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:58:13.074564+00
f62a648e-53ac-4159-b7c4-dd89112d2d0a	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:58:40.321415+00
84c3da59-c99a-4ec6-b2f9-7578ff73feea	\N	\N	info	Gas fee 0.8813 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:59:39.842504+00
c0c19f46-3dab-4534-9f70-b72b13a57951	\N	\N	info	Gas fee 0.6265 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:59:53.269112+00
02963b40-c880-44bf-9f55-a81fc63a1f87	\N	\N	info	Gas fee 0.4607 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 03:00:04.96494+00
84ba0db8-2993-4916-8420-24cde2a00b61	\N	\N	info	Gas fee 0.4364 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 03:00:18.45694+00
fdf5c1ae-6024-4921-a3fa-c0603a850a99	\N	\N	info	Gas fee 0.7162 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:21.849843+00
44777f80-916a-4b3a-b1c1-92a9ff11cfe5	\N	\N	info	Gas fee 0.7516 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:22.683243+00
d53cac29-a546-406f-8ca1-965535371441	\N	\N	info	Gas fee 0.7484 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:59.053089+00
f8d7785e-0731-4171-b15d-a050f8faa21d	\N	\N	info	Gas fee 0.8118 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:47.713213+00
4c66974f-d4e5-4751-a581-40b512dcc368	\N	\N	info	Gas fee 0.8369 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:24.093362+00
17b441fb-a064-4a5a-b4a7-bb6fd8559ed0	\N	\N	info	Gas fee 0.8441 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:48.444242+00
8dca1fc8-8a1d-4ffd-8a0b-dc0d04f58fda	\N	\N	info	Gas fee 0.8544 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:37.054452+00
66b7f03f-6f1c-4e3b-98e6-ea56ba1f1455	\N	\N	info	Gas fee 1.1442 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:38.025246+00
8f05e7a1-92ef-4606-a61a-202533b66c7c	\N	\N	info	Gas fee 0.8799 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:37.126915+00
99e5c479-b006-4bba-ab6b-fd3b3c6ce3f4	\N	\N	info	Gas fee 0.8622 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:13.694799+00
6f153a90-fde0-4d4e-a736-66c1b80ecf8f	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:02.34236+00
9fdcb7a9-b3af-439f-a245-94ccade37f27	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:03.22492+00
5d495a58-3997-457e-a247-82d763a9bfe7	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:52.084446+00
991231c9-9d5b-483e-a21d-88a9ed40263b	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:16.362345+00
4aac0677-4e1c-4b61-8cd4-608fd45861c7	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:53.140485+00
00ca4438-9fd9-4670-9fe4-4a048b3f418b	\N	\N	info	Gas fee 0.5759 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:47:36.414956+00
04ca44aa-93fa-4b59-a281-442a617332aa	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:58:25.452948+00
c7b79993-3037-4afe-bfcc-c2ec89618a36	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:59:14.231741+00
fd66404e-a853-46ba-9481-9e85b8e6be65	\N	\N	info	Gas fee 0.9129 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:59:26.700377+00
fadddaa0-2065-4231-bebf-1beeb9f21bfc	\N	\N	info	Gas fee 0.7246 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:27.878084+00
ca343df0-b146-4c96-8fdf-ae499883bdd0	\N	\N	info	Gas fee 0.7378 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:28.709864+00
24ac757f-2d95-44e3-abf0-e2151d70976c	\N	\N	info	Gas fee 0.7484 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:05.126041+00
c4fc5973-68aa-4d3a-b6c8-20daa15dd7d6	\N	\N	info	Gas fee 0.8027 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:41.6558+00
b6865d7f-59f1-4b43-887e-ced6a7c48933	\N	\N	info	Gas fee 0.8404 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:18.043145+00
2e644b78-b3f3-4450-8020-33779cfde4aa	\N	\N	info	Gas fee 0.8525 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:06.676998+00
bc629eca-bcd7-455c-a51d-6532692e04c0	\N	\N	info	Gas fee 0.8332 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:43.181833+00
f1cfbedd-09cb-4dad-bc59-a5bbf6ff0f82	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:05.352961+00
9849275a-cbd3-4a76-9ec9-4aa88ef83ec7	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:41.893377+00
77426111-5801-40b7-9917-f36c2e872f41	\N	\N	info	Gas fee 0.9122 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:06.227006+00
f26bc500-de45-44e8-9a92-9c32575d0601	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:30.588332+00
447f25a9-4a34-4ec3-ae0a-538deacb3794	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:19.280057+00
899eb3cb-fa54-4e06-80e7-84eedd9852a0	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:55.827093+00
563280b8-eb6f-4e99-a3a3-97eb182879bc	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:20.199995+00
6a47db2c-126b-4578-87f0-d67c145aee0c	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:56.882137+00
e0a7eaa4-5823-4457-8816-bf61fce4e61d	\N	\N	info	Gas fee 0.5619 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:47:48.620687+00
62b52ebf-e6af-434a-8200-792adf6c1efd	\N	\N	info	Gas fee 0.7016 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:33.98771+00
bab81040-774c-4691-bf5a-1669bcbd7224	\N	\N	info	Gas fee 0.7378 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:20:34.780336+00
f670fdf8-8ced-471a-b338-2c8b16ea60e3	\N	\N	info	Gas fee 0.7764 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:21:23.443699+00
499910c5-0a24-44ae-929c-dc7acbe9f9e1	\N	\N	info	Gas fee 0.7352 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:58.182797+00
38a3126c-8562-4f37-b1e9-6ff0813c05aa	\N	\N	info	Gas fee 0.8068 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:22:12.016068+00
392326bc-86fa-4a82-8a86-c1b4ef2887a4	\N	\N	info	Gas fee 0.8525 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:12.754352+00
754ada01-3098-4802-bf1f-0cefdfa347f0	\N	\N	info	Gas fee 0.8537 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:24.906141+00
b36d80b9-11b3-4acc-b9e0-8011430eaa69	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:11.417643+00
4797dc6a-00da-4665-bb2a-1a7585174c29	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:47.988727+00
2ef39feb-a8bc-403f-8b10-68be3fe92fb9	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:00.141111+00
8c4d3391-48d3-4729-8af1-7ea61a050ae9	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:36.73799+00
14d878ce-329d-4f51-a8af-8875fb302f89	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:13.238329+00
99df5117-6347-45cf-b975-0108d596d8e1	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:25.382934+00
e41a9668-1cf9-42ca-b19a-637f25ff555c	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:01.906667+00
1b49128d-b951-44e5-9fe0-2da789cbbfe9	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:34:02.910143+00
28f46507-e774-42e6-9e0c-e20b5da86bca	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:34:28.231146+00
b0424023-c50f-4485-a103-1839437034a2	\N	\N	info	Gas fee 0.5458 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:48:01.613851+00
b167c78b-3a41-4a31-a502-bdb4dafb85dc	\N	\N	info	Gas fee 0.5371 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:48:14.398501+00
e663c0a0-b2ff-4bb5-b9d1-a4c68544bd72	\N	\N	info	Gas fee 0.7052 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:40.004762+00
c14ff71a-8b9b-4d82-8342-465c73908dd6	\N	\N	info	Gas fee 0.7317 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:52.141018+00
447872bb-a0ac-4067-b250-5bd682760c3c	\N	\N	info	Gas fee 0.8593 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:23:55.292645+00
561f769d-5f00-4927-82d3-42f249a881d5	\N	\N	info	Gas fee 1.1442 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:43.961079+00
060991a2-4f75-4d3b-9342-5252c9eb6ab0	\N	\N	info	Gas fee 0.8529 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:43.245208+00
35788180-9bd9-4687-90aa-eac3c937be44	\N	\N	info	Gas fee 0.8752 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:31.950811+00
c416a1e4-05fb-48cb-a287-f507790397c7	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:08.399526+00
dc4a3fd4-d9f6-4ec3-bafd-c36b87045004	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:57.169909+00
d59c7554-34e9-433a-8a48-2f8541dee647	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:33.849645+00
f3bf19d0-48d5-4fac-84bc-2c5e628376b2	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:22.463892+00
ef548b36-12f2-45f3-bd1f-00dc3788d419	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:47.044023+00
04e9c08e-5f90-4655-ac22-6bc09eeff5b6	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:17.514083+00
c9fb0ccd-dac2-406d-bf70-e3a8c3cb6642	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:54.041276+00
8b5336e2-f7b4-4cd0-be90-3c379e88d338	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:42.799105+00
c1013154-ac6f-40b4-ba8d-2723b3be0c4c	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:07.163106+00
bd5f25f4-5ebd-42ea-972c-ecede3f451be	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:31.461423+00
f1db94fb-4bce-4aa8-86d1-993c47e79bb9	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:07.996903+00
c9262422-4159-472e-9c39-ac4a52060163	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:32.36578+00
c0681467-c1bb-472a-b1d1-f471e830cb2b	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:34:09.073898+00
6b4c82fe-367e-44e4-8cf9-22d6e83e773d	\N	\N	info	Bot worker started	2026-04-30 18:55:46.162566+00
eb616adc-20f8-429d-a848-7edbe31ea1a9	\N	\N	info	Gas fee 0.5557 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:56:11.488281+00
1bce1fdb-ffcb-434b-816e-4094e9470e5b	\N	\N	info	Gas fee 0.4520 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:57:00.223816+00
c5258647-490b-4392-987b-cf9b50af3611	\N	\N	info	Gas fee 0.4457 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:57:36.759419+00
094efb98-b9e4-43ae-ab7c-796b2f7f2c54	\N	\N	info	Gas fee 0.4022 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:58:26.295903+00
6272388c-1e23-4934-8aaa-d6a1efa499e7	\N	\N	info	Gas fee 0.4089 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:59:03.227+00
f45048aa-0454-473a-a9a2-227bc6923826	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	info	Deferring CBTC_TO_USDCx: route gas 1.0779 CC exceeds ceiling 0.260000 CC (network probe was 0.0374 CC)	2026-04-30 18:59:31.812898+00
60147158-e9ec-4fb6-b27b-d85ab89bdd43	\N	\N	info	Gas fee 1.0191 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:59:58.957335+00
a8ca94c4-c0c7-434a-b165-7897315d1245	\N	\N	info	Gas fee 0.7775 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:00:23.391514+00
fbd67183-451d-49a4-b8fc-91d3bc50dde2	\N	\N	info	Gas fee 0.5706 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:00:47.829556+00
b7f30ee5-8946-4db8-a7cc-c6bc2beb281d	\N	\N	info	Gas fee 0.4185 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:01:36.507685+00
91a4af42-f56d-4d52-8018-af8d5d72c1d1	\N	\N	info	Gas fee 0.4304 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:02:13.013669+00
63dea00b-32c5-468e-893a-45e4ac7361ce	\N	\N	info	Gas fee 0.5008 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:03:01.755246+00
baca7d67-0522-4312-b8b0-ea3868280b98	\N	\N	info	Gas fee 0.5470 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:03:50.695149+00
0357ca67-2dda-4b5a-b98e-f996e40fd771	\N	\N	info	Gas fee 0.5113 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:04:02.843995+00
fffae743-c0db-4366-b7e2-af66de3c66e9	\N	\N	info	Gas fee 0.4039 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:04:39.28703+00
8600a35a-c8d0-4095-adf4-cd51fbd81310	\N	\N	info	Gas fee 0.4529 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:05:03.684372+00
706f20c7-429b-4de6-a2d4-7dae5732eb23	\N	\N	info	Gas fee 0.4142 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:05:27.971792+00
ad4c666f-03b6-4e6b-9db8-1a03e2516dad	\N	\N	info	Gas fee 0.4250 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:06:04.406752+00
a099d8df-99b4-4230-bfa3-ede0fdc54657	\N	\N	info	Bot worker started	2026-05-01 02:34:27.077788+00
d88b4b2f-4fe3-445e-bd13-d82551ec4feb	\N	\N	info	Gas fee 0.8280 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:34:29.852859+00
b6af0d92-6515-4858-b629-25aa56dd3355	\N	\N	info	Gas fee 0.8534 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:35:54.408951+00
5427480d-0424-48e4-99c1-3a16917a6839	\N	\N	info	Gas fee 0.8534 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:36:04.524325+00
37dd149f-3de7-4f90-a54d-ad62114bfeb5	\N	\N	info	Gas fee 0.8472 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:36:14.925658+00
c6f072d5-ef49-4b17-82a6-5fbc637763fb	\N	\N	info	Gas fee 0.8472 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:36:26.615093+00
6f09d142-b377-4f41-a92b-c9d4d0c81d78	\N	\N	info	Gas fee 0.8472 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:36:44.425534+00
48074035-1099-4f7e-a59c-c61549ea30ff	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	info	Deferring CBTC_TO_USDCx: route gas 1.2455 CC exceeds ceiling 0.260000 CC (network probe was 0.0951 CC)	2026-05-01 02:37:30.461438+00
e5252877-62e0-4713-ba2e-d0daefd26a13	\N	\N	info	Gas fee 0.9031 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:37:45.419513+00
2af7a3f3-5e87-454b-b07e-e3f9b81a756e	\N	\N	info	Gas fee 0.7359 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:37:55.623289+00
2ccbd210-0634-4a0a-bbe3-d0cc08c91900	\N	\N	info	Gas fee 0.6878 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:38:06.643748+00
84c038d7-1443-4940-a7f7-b69cf028f87e	\N	\N	info	Gas fee 0.6290 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:38:17.0129+00
f7397343-6acc-4988-8bd8-da455eb990bc	\N	\N	info	Gas fee 0.8986 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:38:28.519383+00
1c044763-7298-45e7-90cb-4debe776dc71	\N	\N	info	Gas fee 0.8552 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:38:38.777862+00
f6ff9606-3572-458a-be56-91d96dd2647f	\N	\N	info	Gas fee 0.8133 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:39:12.097603+00
f8f144fd-897e-44d5-be27-2f2619d56670	\N	\N	info	Gas fee 0.8452 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:40:47.945409+00
da5f6a95-f1fb-4c2b-ade9-c6363ab23fca	\N	\N	info	Gas fee 0.8293 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:41:26.763964+00
bc3370c8-f4dd-41d0-83a6-0acfa271a0fe	\N	\N	info	Gas fee 0.7079 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:41:51.123119+00
af503ef2-0e11-471f-9790-912272efc825	\N	\N	info	Gas fee 0.6528 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:42:03.993234+00
a2817752-c824-446a-8620-211ffab6ff18	\N	\N	info	Gas fee 0.9630 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:42:58.84872+00
c860dfc7-1f60-4db7-b638-b03975e30fae	\N	\N	info	Gas fee 0.8531 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:43:10.327987+00
90cac50b-7b0f-4bb2-9d99-902933fcf307	\N	\N	info	Gas fee 0.7569 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:43:33.093733+00
db76ee04-8d84-45cc-8e97-fc3b5149c6bf	\N	\N	info	Gas fee 0.5554 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:44:40.688464+00
5161b718-93f2-4ae2-b2f6-d99286d057b9	\N	\N	info	Gas fee 0.5226 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:44:51.936438+00
81f2504a-2a28-425e-a8fa-69a46961d0da	\N	\N	info	Gas fee 0.5971 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:45:40.718634+00
8b8bf505-4ade-4f07-ba89-eb30742d3f89	\N	\N	info	Gas fee 0.6349 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:46:14.631167+00
181bb0d5-0472-4536-aa1d-4c388ba412a2	\N	\N	info	Gas fee 0.5238 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:48:24.921384+00
3f333c56-fe6f-4f81-adc3-fc3bfb84c983	\N	\N	info	Gas fee 0.5107 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:48:37.736617+00
581689ec-79f0-425c-a73b-10090ad2fbfb	\N	\N	info	Gas fee 0.5040 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:48:49.373585+00
09ee1cc0-2d94-4fbe-a723-9c96b00e3632	\N	\N	info	Gas fee 0.7317 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:19:46.091548+00
2432eb7c-dcb0-43bf-9180-22ade9e55c71	\N	\N	info	Gas fee 0.8338 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:01.346039+00
d5287ca5-bbe2-4ea5-b288-6bca62f7fbcd	\N	\N	info	Gas fee 0.8609 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:25.723344+00
2bcf70cb-4529-436d-bb35-cd38d3d5fe95	\N	\N	info	Gas fee 0.8697 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:24:50.153691+00
29cea3a5-6fb6-4c23-b3ca-d6e0a28f8437	\N	\N	info	Gas fee 0.8501 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:00.653684+00
9243e8ec-f87f-43d6-8ff7-174120b7e71d	\N	\N	info	Gas fee 0.8529 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:25:49.407547+00
8aa88f00-1723-4e65-a827-e221b2310261	\N	\N	info	Gas fee 0.8752 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:38.028723+00
ddbf70e1-9c2f-430f-bca7-818785b9d29b	\N	\N	info	Gas fee 0.8830 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:26:50.155314+00
cd81dc62-330d-4c0f-8d56-4c6b9a41d2d4	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:26.691416+00
033478ae-c43d-40e2-908c-ac697f691565	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:27:51.092354+00
4b9eb720-0b4d-4ebe-9b33-fcac06ffa522	\N	\N	info	Gas fee 0.8833 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:28:15.408941+00
f5842af7-ba0d-40d7-bd19-0c1365649cd5	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:04.243831+00
9c32175e-b8db-431a-882f-e9ea2dfcd0db	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:29:40.861044+00
1d9ef928-a0f9-4c15-a5c9-3e7030f3ac58	\N	\N	info	Gas fee 0.8842 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:30:23.58986+00
710e2a9c-a33d-476e-a925-6d3d2173c576	\N	\N	info	Gas fee 0.9131 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:12.303825+00
7330231e-9ad1-4b93-9d6c-785f389beb59	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:31:48.883204+00
7405b38f-cebe-41de-b546-5e6e9322f317	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:32:37.586515+00
3e0aa0ff-f568-4e10-b53d-b47dd25bf64b	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:14.065504+00
ea0bfbc6-a7e4-48d8-b40a-2561a6b0e84e	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:33:38.537677+00
5243e777-a068-40fd-be46-9f8681d414c8	\N	\N	info	Gas fee 0.9057 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 17:34:15.051697+00
b4c6b995-f344-4ece-8e2f-729fcfef137a	\N	\N	info	Gas fee 0.6236 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:55:46.844088+00
9cbb8dab-a3e1-4622-a65e-990d03cee6ea	\N	\N	info	Gas fee 0.5277 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:56:23.638878+00
b30b095c-d59b-4dbf-bfbc-02a90c544f37	\N	\N	info	Gas fee 0.4312 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:56:48.007139+00
bb4e5e99-5979-415d-b588-b229b413c4b7	\N	\N	info	Gas fee 0.4130 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:57:12.407149+00
da18258d-e2df-4b8b-b1b4-d16e66b8367d	\N	\N	info	Gas fee 0.3931 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:58:01.912879+00
2289b85b-1676-4f39-b3a1-9662bb6877c9	\N	\N	info	Gas fee 0.3967 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:58:50.711141+00
f6891b08-3b0d-401a-91aa-8ca744270c99	\N	\N	info	Gas fee 0.4579 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:59:15.477362+00
c7d34a45-45f2-4ea4-a7a8-1aff2e2c7204	\N	\N	info	Gas fee 1.0792 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 18:59:46.583176+00
f59e9666-409b-4bdc-af91-af5fdc6dee85	\N	\N	info	Gas fee 0.6645 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:00:35.546423+00
5daf6b12-360f-4072-90c2-83e072606f9b	\N	\N	info	Gas fee 0.4347 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:01:24.389408+00
08b33c65-f5a3-4e70-9660-71982188fefc	\N	\N	info	Gas fee 0.4026 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:01:48.665579+00
940823a3-fbd2-4546-92d5-bd3c67964eb0	\N	\N	info	Gas fee 0.4079 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:02:25.119125+00
60a6f685-d605-400b-a8a5-e61b177b8afc	\N	\N	info	Gas fee 0.4725 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:02:49.507556+00
cb222eb3-122b-44a6-8a17-53807196e209	\N	\N	info	Gas fee 0.4233 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:03:26.328739+00
3cf1b4ec-700c-4278-9f56-0be5d7240da9	\N	\N	info	Gas fee 0.4048 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:04:15.002731+00
7a2c47a8-2c94-4d67-94bd-a835b7077e55	\N	\N	info	Gas fee 0.4210 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:04:51.531294+00
d147967f-82e5-41e1-a099-c05b05d064d8	\N	\N	info	Gas fee 0.4156 CC exceeds ceiling 0.260000 CC; holding	2026-04-30 19:05:40.106231+00
4c95717d-74b3-4a82-9f12-fc7ffdcf58dd	\N	\N	info	Gas fee 0.8375 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:34:43.369658+00
75ddeeb1-6c65-4cd0-9ccd-182e5accad8b	\N	\N	info	Gas fee 0.8478 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:34:55.691356+00
11b0bdf1-7b4d-417c-bf90-f26f11c6e9a9	\N	\N	info	Gas fee 0.8478 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:35:08.86214+00
8b39ee78-e371-45c4-b63d-e1b656c2cc74	\N	\N	info	Gas fee 0.8312 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:35:20.845522+00
30b53ed2-b231-4b64-8f7f-11b21c36f449	\N	\N	info	Gas fee 0.8852 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:36:57.463742+00
2aa2d5b1-f6f6-458b-87ea-85f7a89a467f	\N	\N	info	Gas fee 0.6155 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:37:09.965844+00
c58b5988-3a43-4743-8a58-811f8a911299	\N	\N	info	Gas fee 0.9113 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:38:55.588018+00
dfa152ba-ef41-43ac-9f04-fa34f13a5f28	\N	\N	info	Gas fee 0.4249 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:40:10.415134+00
1da1567a-5595-440c-b777-4b42dd56a77d	\N	\N	info	Gas fee 0.8293 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:41:14.229914+00
f8feecc4-2cec-4e20-ad7d-a9476f84b054	\N	\N	info	Gas fee 0.9990 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:42:31.65573+00
e97d8456-a445-4c7e-a3ee-0a9ffa9e6fe5	\N	\N	info	Gas fee 0.7981 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:43:20.388449+00
7a4c9920-48d5-49ce-afbc-cfa821812949	\N	\N	info	Gas fee 0.6070 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:44:20.102705+00
a4fe77a0-e0e7-43e6-bf74-97466c714879	\N	\N	info	Gas fee 0.5698 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:44:30.377869+00
66fbf2c5-ac5e-4abc-bee0-517e1c81ee8c	\N	\N	info	Gas fee 0.5774 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:45:18.320955+00
429cd980-6be1-424b-9348-de4c9d7c2854	\N	\N	info	Gas fee 0.6142 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:45:51.837104+00
60b87d8a-a1cf-4400-9697-6a4ba359ce5b	\N	\N	info	Gas fee 0.5915 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:46:01.989227+00
32434505-967c-42ac-8a68-85ee495db9b7	\N	\N	info	Gas fee 0.6827 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:46:25.007715+00
3219ce85-8a89-4361-8b48-f8b457f575ae	\N	\N	info	Gas fee 0.6666 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:46:36.746677+00
6e3fd721-5e0c-437f-bb56-50bffe62e5c0	\N	\N	info	Gas fee 0.5040 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:49:03.639644+00
d230b7af-a1a1-4d89-be76-11e91edcd2bd	\N	\N	info	Gas fee 1.7158 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:49:28.179521+00
d872015b-7dd0-4431-8e51-616da8729342	\N	\N	info	Gas fee 1.2641 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:49:41.321898+00
113a3bae-09b8-4742-b187-7670233faa9e	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:50:31.496028+00
5777d478-e130-4401-af98-41bf73f1e412	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:50:42.31506+00
b3d03934-95d9-4323-8728-e5ec5e43af6c	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:51:15.869609+00
163a6b43-a2f3-4f0a-ba2f-77a9adb933f3	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:51:52.616551+00
51a15252-6636-4fb3-98c3-6545d5b502af	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:53:26.53571+00
ebef4353-f4db-4a8b-956b-890dc32aca41	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:54:28.171954+00
9f7d6284-6edb-4f17-90fb-50d06a269797	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:55:02.288652+00
9de40c2a-43e9-4808-b2b0-3bf066841684	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:55:12.439155+00
eb5cc388-da15-4ec7-94f0-d795804578f7	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:55:51.21504+00
609bf5b9-efd8-412c-98d7-2a096ce67576	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:56:06.400268+00
b2e4676f-03a1-4f6a-8122-5767302bf891	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:57:17.70314+00
b724d1e2-c74e-412b-94b4-8103ae7cfb38	\N	\N	info	Gas fee 1.0440 CC exceeds ceiling 0.260000 CC; holding	2026-05-01 02:57:52.623455+00
\.


--
-- Data for Name: bot_settings; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.bot_settings (id, max_trades_per_day, swap_mode, poll_interval_sec, take_profit_pct, stop_loss_pct, daily_drawdown_limit_cc, max_cc_per_trade, gas_reserved_cc, max_canton_gas_fee_cc, fee_watch_interval_sec, random_delay_min_sec, random_delay_max_sec, updated_at, max_slippage_pct) FROM stdin;
singleton	25	USDCx_CBTC_BACK_AND_FORTH	2.000	0.000000	0.000000	0.000000	0.000000	1.000000	0.260000	2.000	10.000	15.000	2026-04-30 14:09:44.848+00	0.020000
\.


--
-- Data for Name: bot_state; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.bot_state (id, running, started_at, current_gas_fee_cc, last_swap_at, last_worker_heartbeat_at, total_swaps_all_time, swaps_today_count, swaps_today_date, updated_at, total_swaps_deferred_all_time, swaps_deferred_today_count, swaps_deferred_today_date) FROM stdin;
singleton	t	2026-04-30 14:22:56.218+00	0.415100	2026-04-30 00:48:06.409487+00	2026-05-01 03:00:41.188306+00	3	0	2026-05-01	2026-05-01 03:00:41.188306+00	11	1	2026-05-01
\.


--
-- Data for Name: swaps; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.swaps (id, account_id, account_name, leg, status, sell_amount, received_amount, gas_fee_cc, error, created_at) FROM stdin;
6ee34bcf-9cd9-4de1-bbec-123cac4e457f	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	CC_TO_CBTC	failed	2.669800000000000000	\N	\N	CantexAPIError: API error 400: {"detail":"Minimum ticket size is 10 CC, or equivalent in other instruments","error":"Too small amount"}\n	2026-04-28 13:09:15.945295+00
1d904875-376f-4089-ab0a-e39b85d727a1	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	USDCx_TO_CC	success	2.076692625500000000	13.676787745900000000	0.375000	\N	2026-04-29 19:07:41.987426+00
45bc3abf-5b3f-4458-aca8-656b2d1d179c	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	CC_TO_CBTC	failed	13.676787745900000000	\N	\N	CantexTimeoutError: Swap confirmation timed out after 60.0s	2026-04-29 19:08:34.340735+00
ccb9fc56-f71d-4c29-ae06-459fcd42946d	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	CBTC_TO_USDCx	success	0.000025318400000000	2.053170066700000000	0.365300	\N	2026-04-30 00:17:37.321147+00
44a6fbe8-2fe5-4118-a856-8d3b562b805a	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	USDCx_TO_CBTC	success	2.053170066700000000	0.000025176300000000	0.599500	\N	2026-04-30 00:27:05.011954+00
94b9dac1-80e4-4370-a323-0738e894a161	84c7a7cb-be84-4fa6-a3b3-6980c589afc7	miracledev	CBTC_TO_USDCx	success	0.000025176300000000	2.024464519700000000	0.840100	\N	2026-04-30 00:45:30.738272+00
\.


--
-- Name: accounts accounts_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.accounts
    ADD CONSTRAINT accounts_pkey PRIMARY KEY (id);


--
-- Name: activity activity_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.activity
    ADD CONSTRAINT activity_pkey PRIMARY KEY (id);


--
-- Name: bot_settings bot_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.bot_settings
    ADD CONSTRAINT bot_settings_pkey PRIMARY KEY (id);


--
-- Name: bot_state bot_state_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.bot_state
    ADD CONSTRAINT bot_state_pkey PRIMARY KEY (id);


--
-- Name: swaps swaps_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.swaps
    ADD CONSTRAINT swaps_pkey PRIMARY KEY (id);


--
-- PostgreSQL database dump complete
--

