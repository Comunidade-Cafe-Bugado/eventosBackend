-- Estrutura do banco no estado da revisao 0007 do Alembic, igual a de producao.
-- Existe porque a revisao 0001 nao cria as tabelas (elas nasceram no Supabase).
-- Usado so no ambiente local. NAO edite para mudar o schema: crie uma revisao em
-- alembic/versions. O setup aplica as revisoes novas depois deste arquivo.
-- Fora daqui: RLS e funcoes RPC, que esta API nao usa.

CREATE TYPE public.app_role AS ENUM (
    'super_admin',
    'admin',
    'moderador',
    'participante'
);

CREATE FUNCTION public.fn_audit_log() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'public'
    AS $$
DECLARE
  v_user_id   UUID;
  v_changes   JSONB := '{}'::jsonb;
  v_entity_id TEXT;
  v_row       JSONB;
BEGIN
  BEGIN
    v_user_id := COALESCE(auth.uid(), current_setting('app.current_user_id', true)::uuid);
  EXCEPTION WHEN OTHERS THEN
    v_user_id := NULL;
  END;

  IF TG_OP = 'DELETE' THEN
    v_row       := row_to_json(OLD)::jsonb;
    v_entity_id := COALESCE(v_row ->> 'id', v_row ->> 'user_id')::TEXT;
    v_changes   := jsonb_build_object('deleted_record', v_row);

    INSERT INTO audit_log (user_id, action, entity, entity_id, changes)
    VALUES (v_user_id, 'DELETE', TG_TABLE_NAME, v_entity_id, v_changes);

    RETURN OLD;

  ELSIF TG_OP = 'INSERT' THEN
    v_row       := row_to_json(NEW)::jsonb;
    v_entity_id := COALESCE(v_row ->> 'id', v_row ->> 'user_id')::TEXT;
    v_changes   := jsonb_build_object('new_record', v_row);

    INSERT INTO audit_log (user_id, action, entity, entity_id, changes)
    VALUES (v_user_id, 'INSERT', TG_TABLE_NAME, v_entity_id, v_changes);

    RETURN NEW;

  ELSIF TG_OP = 'UPDATE' THEN
    v_row       := row_to_json(NEW)::jsonb;
    v_entity_id := COALESCE(v_row ->> 'id', v_row ->> 'user_id')::TEXT;

    SELECT jsonb_object_agg(
      key,
      jsonb_build_object('before', old_row -> key, 'after', new_row -> key)
    )
    INTO v_changes
    FROM (
      SELECT row_to_json(OLD)::jsonb AS old_row, row_to_json(NEW)::jsonb AS new_row
    ) t,
    LATERAL (
      SELECT key
      FROM jsonb_each(row_to_json(NEW)::jsonb)
      WHERE row_to_json(NEW)::jsonb -> key IS DISTINCT FROM row_to_json(OLD)::jsonb -> key
        AND key NOT IN ('updated_at', 'created_at')
    ) changed_keys;

    IF v_changes IS NOT NULL AND v_changes <> '{}'::jsonb THEN
      INSERT INTO audit_log (user_id, action, entity, entity_id, changes)
      VALUES (v_user_id, 'UPDATE', TG_TABLE_NAME, v_entity_id, v_changes);
    END IF;

    RETURN NEW;
  END IF;

  RETURN NULL;
END;
$$;

CREATE FUNCTION public.set_comunidade_created_by() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    AS $$
BEGIN
  NEW.created_by := auth.uid();
  RETURN NEW;
END;
$$;

CREATE FUNCTION public.set_galeria_album_created_by() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    AS $$
BEGIN
  NEW.created_by := auth.uid();
  RETURN NEW;
END;
$$;

CREATE FUNCTION public.set_galeria_foto_uploaded_by() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    AS $$
BEGIN
  NEW.uploaded_by := auth.uid();
  RETURN NEW;
END;
$$;

CREATE FUNCTION public.set_tag_created_by() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    AS $$
BEGIN
  NEW.created_by := auth.uid();
  RETURN NEW;
END;
$$;

CREATE FUNCTION public.update_updated_at_column() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$;

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);

CREATE TABLE public.audit_log (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid,
    action text NOT NULL,
    entity text NOT NULL,
    entity_id text NOT NULL,
    changes jsonb DEFAULT '{}'::jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT audit_log_action_check CHECK ((action = ANY (ARRAY['INSERT'::text, 'UPDATE'::text, 'DELETE'::text])))
);

CREATE TABLE public.comunidades (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    nome text NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    created_by uuid
);

CREATE TABLE public.contribuintes (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    github_username text NOT NULL,
    nome text NOT NULL,
    avatar_url text NOT NULL,
    github_url text NOT NULL,
    linkedin_url text,
    portfolio_url text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

CREATE TABLE public.evento_tags (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    evento_id uuid NOT NULL,
    tag_id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now()
);

CREATE TABLE public.eventos (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    nome text NOT NULL,
    data_evento text NOT NULL,
    horario text NOT NULL,
    dia_semana text NOT NULL,
    periodo text NOT NULL,
    link text NOT NULL,
    imagem text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    descricao text,
    modalidade text,
    endereco text,
    cidade text,
    estado text,
    created_by uuid,
    status text DEFAULT 'publicado'::text,
    slug text NOT NULL,
    motivo_recusa text,
    CONSTRAINT ck_eventos_status CHECK ((status = ANY (ARRAY['rascunho'::text, 'publicado'::text, 'arquivado'::text, 'em_analise'::text, 'recusado'::text]))),
    CONSTRAINT eventos_periodo_check CHECK ((periodo = ANY (ARRAY['Matinal'::text, 'Diurno'::text, 'Vespertino'::text, 'Noturno'::text])))
);

CREATE TABLE public.galeria_albuns (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    evento_id uuid,
    comunidade_id uuid,
    created_by uuid,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

CREATE TABLE public.galeria_fotos (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    album_id uuid NOT NULL,
    url text NOT NULL,
    storage_path text,
    legenda text,
    ordem integer DEFAULT 0,
    uploaded_by uuid,
    created_at timestamp with time zone DEFAULT now()
);

CREATE TABLE public.tags (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    nome text NOT NULL,
    cor text DEFAULT '#2563eb'::text,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now(),
    created_by uuid
);

CREATE TABLE public.user_profiles (
    user_id uuid NOT NULL,
    nome text,
    sobrenome text,
    github_username text,
    avatar_url text,
    updated_at timestamp with time zone DEFAULT now(),
    linkedin_url text,
    data_nascimento date,
    genero text,
    whatsapp text,
    provider text,
    cargo_atual text,
    empresa text,
    area_atuacao text,
    nivel_experiencia text,
    portfolio_url text,
    bio text,
    CONSTRAINT ck_user_profiles_genero CHECK (((genero IS NULL) OR (genero = ANY (ARRAY['Masculino'::text, 'Feminino'::text, 'Outro'::text, 'Prefiro não informar'::text])))),
    CONSTRAINT ck_user_profiles_idade_minima CHECK (((data_nascimento IS NULL) OR (data_nascimento <= (CURRENT_DATE - '18 years'::interval)))),
    CONSTRAINT ck_user_profiles_nivel_experiencia CHECK (((nivel_experiencia IS NULL) OR (nivel_experiencia = ANY (ARRAY['Estagiário'::text, 'Júnior'::text, 'Pleno'::text, 'Sênior'::text, 'Especialista/Staff'::text])))),
    CONSTRAINT ck_user_profiles_provider CHECK (((provider IS NULL) OR (provider = ANY (ARRAY['email'::text, 'google'::text, 'github'::text]))))
);

CREATE TABLE public.user_roles (
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    user_id uuid NOT NULL,
    role public.app_role DEFAULT 'moderador'::public.app_role NOT NULL,
    created_at timestamp with time zone DEFAULT now(),
    updated_at timestamp with time zone DEFAULT now()
);

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.comunidades
    ADD CONSTRAINT comunidades_nome_key UNIQUE (nome);

ALTER TABLE ONLY public.comunidades
    ADD CONSTRAINT comunidades_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.contribuintes
    ADD CONSTRAINT contribuintes_github_username_key UNIQUE (github_username);

ALTER TABLE ONLY public.contribuintes
    ADD CONSTRAINT contribuintes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.evento_tags
    ADD CONSTRAINT evento_tags_evento_id_tag_id_key UNIQUE (evento_id, tag_id);

ALTER TABLE ONLY public.evento_tags
    ADD CONSTRAINT evento_tags_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.eventos
    ADD CONSTRAINT eventos_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.eventos
    ADD CONSTRAINT eventos_slug_unique UNIQUE (slug);

ALTER TABLE ONLY public.galeria_albuns
    ADD CONSTRAINT galeria_albuns_evento_id_unique UNIQUE (evento_id);

ALTER TABLE ONLY public.galeria_albuns
    ADD CONSTRAINT galeria_albuns_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.galeria_fotos
    ADD CONSTRAINT galeria_fotos_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_nome_key UNIQUE (nome);

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.user_profiles
    ADD CONSTRAINT user_profiles_pkey PRIMARY KEY (user_id);

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_user_id_key UNIQUE (user_id);

CREATE INDEX idx_audit_log_action ON public.audit_log USING btree (action);

CREATE INDEX idx_audit_log_created_at ON public.audit_log USING btree (created_at DESC);

CREATE INDEX idx_audit_log_entity ON public.audit_log USING btree (entity);

CREATE INDEX idx_audit_log_user_id ON public.audit_log USING btree (user_id);

CREATE INDEX idx_comunidades_created_by ON public.comunidades USING btree (created_by);

CREATE INDEX idx_comunidades_nome ON public.comunidades USING btree (nome);

CREATE INDEX idx_contribuintes_nome ON public.contribuintes USING btree (nome);

CREATE INDEX idx_evento_tags_evento ON public.evento_tags USING btree (evento_id);

CREATE INDEX idx_evento_tags_tag ON public.evento_tags USING btree (tag_id);

CREATE INDEX idx_eventos_created_by ON public.eventos USING btree (created_by);

CREATE INDEX idx_eventos_data ON public.eventos USING btree (data_evento);

CREATE INDEX idx_eventos_slug ON public.eventos USING btree (slug);

CREATE INDEX idx_eventos_status ON public.eventos USING btree (status);

CREATE INDEX idx_galeria_albuns_comunidade_id ON public.galeria_albuns USING btree (comunidade_id);

CREATE INDEX idx_galeria_albuns_created_by ON public.galeria_albuns USING btree (created_by);

CREATE INDEX idx_galeria_albuns_evento_id ON public.galeria_albuns USING btree (evento_id);

CREATE INDEX idx_galeria_fotos_album_id ON public.galeria_fotos USING btree (album_id);

CREATE INDEX idx_galeria_fotos_uploaded_by ON public.galeria_fotos USING btree (uploaded_by);

CREATE INDEX idx_tags_created_by ON public.tags USING btree (created_by);

CREATE INDEX idx_tags_nome ON public.tags USING btree (nome);

CREATE INDEX idx_user_profiles_user_id ON public.user_profiles USING btree (user_id);

CREATE INDEX idx_user_roles_role ON public.user_roles USING btree (role);

CREATE INDEX idx_user_roles_user_id ON public.user_roles USING btree (user_id);

CREATE INDEX ix_eventos_created_by ON public.eventos USING btree (created_by);

CREATE INDEX ix_eventos_status_data_evento ON public.eventos USING btree (status, data_evento);

CREATE TRIGGER trg_audit_comunidades AFTER INSERT OR DELETE OR UPDATE ON public.comunidades FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_contribuintes AFTER INSERT OR DELETE OR UPDATE ON public.contribuintes FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_eventos AFTER INSERT OR DELETE OR UPDATE ON public.eventos FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_galeria_albuns AFTER INSERT OR DELETE OR UPDATE ON public.galeria_albuns FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_galeria_fotos AFTER INSERT OR DELETE OR UPDATE ON public.galeria_fotos FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_tags AFTER INSERT OR DELETE OR UPDATE ON public.tags FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_user_profiles AFTER INSERT OR DELETE OR UPDATE ON public.user_profiles FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trg_audit_user_roles AFTER INSERT OR DELETE OR UPDATE ON public.user_roles FOR EACH ROW EXECUTE FUNCTION public.fn_audit_log();

CREATE TRIGGER trigger_set_comunidade_created_by BEFORE INSERT ON public.comunidades FOR EACH ROW EXECUTE FUNCTION public.set_comunidade_created_by();

CREATE TRIGGER trigger_set_galeria_album_created_by BEFORE INSERT ON public.galeria_albuns FOR EACH ROW EXECUTE FUNCTION public.set_galeria_album_created_by();

CREATE TRIGGER trigger_set_galeria_foto_uploaded_by BEFORE INSERT ON public.galeria_fotos FOR EACH ROW EXECUTE FUNCTION public.set_galeria_foto_uploaded_by();

CREATE TRIGGER trigger_set_tag_created_by BEFORE INSERT ON public.tags FOR EACH ROW EXECUTE FUNCTION public.set_tag_created_by();

CREATE TRIGGER update_comunidades_updated_at BEFORE UPDATE ON public.comunidades FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

CREATE TRIGGER update_contribuintes_updated_at BEFORE UPDATE ON public.contribuintes FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

CREATE TRIGGER update_eventos_updated_at BEFORE UPDATE ON public.eventos FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

CREATE TRIGGER update_galeria_albuns_updated_at BEFORE UPDATE ON public.galeria_albuns FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

CREATE TRIGGER update_tags_updated_at BEFORE UPDATE ON public.tags FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

CREATE TRIGGER update_user_profiles_updated_at BEFORE UPDATE ON public.user_profiles FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

CREATE TRIGGER update_user_roles_updated_at BEFORE UPDATE ON public.user_roles FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();

ALTER TABLE ONLY public.audit_log
    ADD CONSTRAINT audit_log_user_id_fkey FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.comunidades
    ADD CONSTRAINT comunidades_created_by_fkey FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.evento_tags
    ADD CONSTRAINT evento_tags_evento_id_fkey FOREIGN KEY (evento_id) REFERENCES public.eventos(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.evento_tags
    ADD CONSTRAINT evento_tags_tag_id_fkey FOREIGN KEY (tag_id) REFERENCES public.tags(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.eventos
    ADD CONSTRAINT eventos_created_by_fkey FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.galeria_albuns
    ADD CONSTRAINT galeria_albuns_comunidade_id_fkey FOREIGN KEY (comunidade_id) REFERENCES public.comunidades(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.galeria_albuns
    ADD CONSTRAINT galeria_albuns_created_by_fkey FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.galeria_albuns
    ADD CONSTRAINT galeria_albuns_evento_id_fkey FOREIGN KEY (evento_id) REFERENCES public.eventos(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.galeria_fotos
    ADD CONSTRAINT galeria_fotos_album_id_fkey FOREIGN KEY (album_id) REFERENCES public.galeria_albuns(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.galeria_fotos
    ADD CONSTRAINT galeria_fotos_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_created_by_fkey FOREIGN KEY (created_by) REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.user_profiles
    ADD CONSTRAINT user_profiles_user_id_fkey FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.user_roles
    ADD CONSTRAINT user_roles_user_id_fkey FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;

INSERT INTO public.alembic_version (version_num) VALUES ('0007');
