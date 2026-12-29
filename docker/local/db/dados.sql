-- Dados FICTICIOS. O repositorio e publico: nunca cole aqui dados reais.
-- As datas sao relativas ao dia da criacao. Se os eventos vencerem, recrie com
-- "docker compose down -v" e "docker compose up".

INSERT INTO tags (id, nome, cor) VALUES
  ('22222222-2222-4222-8222-000000000001', 'Frontend', '#2563eb'),
  ('22222222-2222-4222-8222-000000000002', 'Backend',  '#16a34a'),
  ('22222222-2222-4222-8222-000000000003', 'Python',   '#0ea5e9'),
  ('22222222-2222-4222-8222-000000000004', 'Carreira', '#db2777');

INSERT INTO eventos (id, nome, slug, descricao, data_evento, horario, dia_semana, periodo, link,
                     modalidade, endereco, cidade, estado, status, motivo_recusa, created_by)
SELECT e.id::uuid, e.nome, e.slug, 'Evento fictício para desenvolvimento local.',
       to_char(current_date + e.dias, 'DD/MM/YYYY'), e.horario,
       (ARRAY['Domingo', 'Segunda-feira', 'Terça-feira', 'Quarta-feira', 'Quinta-feira',
              'Sexta-feira', 'Sábado'])[extract(dow FROM current_date + e.dias)::int + 1],
       e.periodo, 'https://example.com/' || e.slug, e.modalidade, e.endereco, e.cidade, e.estado,
       e.status, e.motivo, ('33333333-3333-4333-8333-00000000000' || e.autor)::uuid
FROM (VALUES
  ('11111111-1111-4111-8111-000000000001', 'Meetup de Angular (exemplo)', 'meetup-angular-exemplo',
   7, '19:00', 'Noturno', 'Presencial', 'Rua Exemplo, 100', 'São Paulo', 'SP', 'publicado', NULL, 1),
  ('11111111-1111-4111-8111-000000000002', 'Live de FastAPI (exemplo)', 'live-fastapi-exemplo',
   14, '20:00', 'Noturno', 'Online', NULL, NULL, NULL, 'publicado', NULL, 2),
  ('11111111-1111-4111-8111-000000000003', 'Hackathon passado (exemplo)', 'hackathon-passado-exemplo',
   -10, '14:00', 'Vespertino', 'Presencial', 'Praça Exemplo, 1', 'Recife', 'PE', 'publicado', NULL, 1),
  ('11111111-1111-4111-8111-000000000004', 'Workshop em análise (exemplo)', 'workshop-em-analise-exemplo',
   20, '09:00', 'Matinal', 'Online', NULL, NULL, NULL, 'em_analise', NULL, 3),
  ('11111111-1111-4111-8111-000000000005', 'Palestra recusada (exemplo)', 'palestra-recusada-exemplo',
   25, '10:00', 'Diurno', 'Online', NULL, NULL, NULL, 'recusado', 'Faltou o link de inscrição.', 3),
  ('11111111-1111-4111-8111-000000000006', 'Rascunho de encontro (exemplo)', 'rascunho-encontro-exemplo',
   30, '18:30', 'Noturno', 'Online', NULL, NULL, NULL, 'rascunho', NULL, 2)
) AS e(id, nome, slug, dias, horario, periodo, modalidade, endereco, cidade, estado, status, motivo, autor);

INSERT INTO evento_tags (evento_id, tag_id) VALUES
  ('11111111-1111-4111-8111-000000000001', '22222222-2222-4222-8222-000000000001'),
  ('11111111-1111-4111-8111-000000000002', '22222222-2222-4222-8222-000000000002'),
  ('11111111-1111-4111-8111-000000000002', '22222222-2222-4222-8222-000000000003'),
  ('11111111-1111-4111-8111-000000000004', '22222222-2222-4222-8222-000000000004');

INSERT INTO comunidades (id, nome) VALUES
  ('44444444-4444-4444-8444-000000000001', 'Comunidade Exemplo');

INSERT INTO contribuintes (github_username, nome, avatar_url, github_url) VALUES
  ('pessoa-exemplo-1', 'Pessoa Exemplo Um', 'https://placehold.co/96x96?text=P1', 'https://github.com/pessoa-exemplo-1'),
  ('pessoa-exemplo-2', 'Pessoa Exemplo Dois', 'https://placehold.co/96x96?text=P2', 'https://github.com/pessoa-exemplo-2');

INSERT INTO galeria_albuns (id, evento_id, comunidade_id) VALUES
  ('55555555-5555-4555-8555-000000000001', '11111111-1111-4111-8111-000000000003',
   '44444444-4444-4444-8444-000000000001');

INSERT INTO galeria_fotos (album_id, url, legenda, ordem) VALUES
  ('55555555-5555-4555-8555-000000000001', 'https://placehold.co/1200x800?text=Foto+1', 'Abertura', 0),
  ('55555555-5555-4555-8555-000000000001', 'https://placehold.co/1200x800?text=Foto+2', NULL, 1);
