# Evaluation run 20261118-130825

40 questions: 40 answered, 0 errors, 0 judge errors. Each cell: mean (number of answered questions the metric applies to).

| Metric | all | scout_report | comparison | screen | refusal |
|---|---|---|---|---|---|
| answer_relevance | 0.967 (30) | 0.900 (10) | 1.000 (10) | 1.000 (10) | — |
| context_precision | 0.667 (6) | 0.667 (6) | — | — | — |
| entity_correct | 1.000 (22) | 1.000 (10) | 1.000 (10) | 1.000 (2) | — |
| facts_match_data | 1.000 (22) | 1.000 (10) | 1.000 (10) | 1.000 (2) | — |
| faithfulness | 0.913 (30) | 0.884 (10) | 0.916 (10) | 0.938 (10) | — |
| intent_correct | 1.000 (40) | 1.000 (10) | 1.000 (10) | 1.000 (10) | 1.000 (10) |
| numbers_backed_by_facts | 1.000 (30) | 1.000 (10) | 1.000 (10) | 1.000 (10) | — |
| refusal_correct | 1.000 (40) | 1.000 (10) | 1.000 (10) | 1.000 (10) | 1.000 (10) |
| screen_filters_respected | 1.000 (10) | — | — | 1.000 (10) | — |
| screen_top1_correct | 1.000 (8) | — | — | 1.000 (8) | — |
| season_correct | 1.000 (20) | 1.000 (10) | 1.000 (10) | — | — |
| similar_roles_compatible | 1.000 (2) | — | — | 1.000 (2) | — |

- Latency (uncached answers, n=24): p50 28.0 s, p95 56.6 s
- Mean tokens per uncached answer: 5202 in, 757 out
- Writer rewrites triggered by the verifier: 24
- Questions where the fallback provider was used: 1

## Failures and flags

- **s06** Scout report for Arnaud Kalimuendo
  - faithfulness: 0.93
  - judge (contradicted): While his link‑up play is limited, he can drop into space and quickly release the ball to teammates [e5]. — Supported by e5 ('However, in terms of dropping away from the opposing defence into space in front of them and linking up with teammates... 
- **s09** Scout report for Bukayo Saka 2022-23
  - faithfulness: 0.00
  - answer_relevance: 0.00
  - context_precision: 0.00
  - judge (contradicted): Saka often starts on the left flank, using his left foot to create width and draw defenders, which opens space for the opposite winger to ex — Passage [e3] explicitly discusses Martinelli and his actions on the left flank, not Bukayo Saka (Saka is mentioned as being on the "right co
  - judge (contradicted): He combines short passes and occasional long balls to generate dangerous individual chances, frequently pulling opposition players out of po — Passage [e3] refers to Martinelli's decision-making and dribbling, not Saka's.
  - judge (relevance none): (whole answer) — The question asks for a scout report for Bukayo Saka in 2022-23 based on his stats and profile facts. The answer discusses Martinelli's role
- **s10** Profile Victor Osimhen's 2022-23 season
  - faithfulness: 0.91
  - context_precision: 0.00
  - judge (unsupported): Osimhen leads the line as a central striker, using his physical presence to hold up play and make runs behind the defence, often drawing fou — Passage e1 does not contain claims about holding up play, making runs behind, drawing fouls, or creating space; sentence uses e1 citation in
- **c02** Compare Pedri, Bellingham and Wirtz in 2023-24
  - faithfulness: 0.91
  - judge (contradicted): Pedri wins a high share of his tackles (65th percentile among central midfielders) and draws many fouls (95th percentile among attacking mid — Pedri draws many fouls, but the source says Pedri's fouls drawn per 90 percentile is 63rd among central midfielders, not 95th among attackin
- **c03** Compare Saliba and Gvardiol in 2024-25
  - faithfulness: 0.82
  - judge (contradicted): Both centre-backs featured heavily, with Saliba playing 88.9% of league minutes and Gvardiol playing 95.8%. — Saliba is described as a centre-back, but Gvardiol's role in the facts is full-back. However, calling both centre-backs or saying Gvardiol i
  - judge (contradicted): Discipline favours Saliba, who receives fewer cards (0.09 per 90) than Gvardiol. — Contradicted by facts: 'Better on cards per 90: Josko Gvardiol' and '[Josko Gvardiol] Cards per 90: 0.05', '[William Saliba] Cards per 90: 0
- **c04** Kane or Lewandowski in 2023-24, who was better?
  - faithfulness: 0.89
  - judge (contradicted): Lewandowski draws fewer fouls per 90 (75th percentile among strikers) — Contradicted/Unsupported: Lewandowski draws *more* fouls (1.80 vs Kane's 1.24, 75th percentile), not fewer.
- **c05** Compare Declan Rice and Moisés Caicedo 2024-25
  - faithfulness: 0.73
  - judge (unsupported): Declan Rice leads the Premier League central midfielders in assists per 90, shots per 90, crosses per 90 and overall goal contributions (92n — Declan Rice plays for Arsenal FC and is in the Premier League, but the sources do not state he leads 'the Premier League central midfielders
  - judge (unsupported): Moisés Caicedo provides more defensive work, topping interceptions, tackles won and combined defensive actions per 90 (56th percentile among — Caicedo does not 'top interceptions' (he is in the 56th percentile, whereas other defensive midfielders have higher), and he doesn't top int
  - judge (contradicted): Rice also enjoys higher availability than Caicedo, though both feature prominently in their teams. — Caicedo's share of possible league minutes is 97.9% compared to Rice's 82.6%, meaning Caicedo actually has higher availability, contradictin
- **c06** Vinicius Junior vs Rodrygo in 2022-23
  - faithfulness: 0.82
  - judge (unsupported): Both Real Madrid wingers contributed similarly in goals and assists, but their shooting profiles differ. — Both players are at Real Madrid, but Rodrygo's role is listed as a striker in the data, not a winger.
  - judge (contradicted): Rodrygo draws fewer fouls per 90 (0.68 per 90) and receives fewer cards per 90 (0.15 per 90) — Contradicted/Error: Rodrygo's fouls committed per 90 is 0.68, not fouls drawn per 90 (fouls drawn per 90 is 1.86).
- **r02** Centre-backs under 23 in Serie A with the most interceptions per 90 in 2024-25
  - faithfulness: 0.78
  - judge (contradicted): All listed players have strong percentile ratings for interceptions per 90 except Giovanni Leoni and Saba Goglichidze. — Contradicted/Unsupported by facts: Pietro Comuzzo and Koni De Winter also have average ratings (56th and 62nd percentile), not strong. Thus,
  - judge (unsupported): Players with lower minutes such as Alan Matturro have limited sample size for assessment. — Unsupported scout commentary about limited sample size not present in facts.
- **r07** Strikers worth under €20M in the Premier League with the best shot accuracy in 2024-25
  - faithfulness: 0.71
  - judge (unsupported): Rodrigo Muniz also ranks in the top decile for accuracy (80th percentile among strikers). — Strikers in the 80th percentile are in the top 20%, not the top decile (top 10%).
  - judge (contradicted): Multiple forwards, including Paul Onuachu, Danny Welbeck and Dominic Calvert‑Lewin, fall around the 52nd percentile among strikers to 52nd p — Paul Onuachu is 69th percentile according to facts, not around the 52nd percentile.
- **r10** Players similar to Virgil van Dijk
  - faithfulness: 0.89
  - judge (contradicted): None of the players match van Dijk’s attacking contribution level, as his non‑penalty goals + assists per 90 is in the strong percentile (87 — Contradicted: Jarell Quansah also has 0.16 per 90 (87th percentile), and Micky van de Ven has 0.15 (86th percentile), matching or nearly mat
