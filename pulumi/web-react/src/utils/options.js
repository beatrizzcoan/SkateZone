// Listas fixas aceitas pela API (mantenha iguais às das Lambdas post_event/put_event e post_track/put_track).

/** Tipo da pista: `value` é o que vai para a API; `label` é o que aparece na tela. */
export const TRACK_TYPES = [
  { value: "Street", label: "Street" },
  { value: "Park", label: "Park / Bowl" },
  { value: "Street/Park", label: "Street + Park" },
  { value: "Mini Ramp", label: "Mini Ramp" },
  { value: "Plaza", label: "Plaza" },
  { value: "Spot", label: "Spot (pico de rua)" },
];

/** Rótulo de um tipo de pista; tipos antigos ou livres aparecem como foram gravados. */
export function trackTypeLabel(value) {
  return TRACK_TYPES.find((t) => t.value === value)?.label || value || "Street";
}

/** RF11: tipo/modalidade do evento. */
export const EVENT_TYPES = ["Campeonato", "Best Trick", "Sessão / Jam", "Aula / Workshop", "Exibição", "Outro"];

/** RF19: estrutura disponível na pista. */
export const TRACK_STRUCTURES = [
  "Corrimão", "Escada", "Caixote", "Banco", "Gap", "Funbox", "Mini ramp", "Half-pipe",
  "Bowl", "Quarter", "Iluminação", "Cobertura", "Banheiro", "Bebedouro", "Estacionamento",
];
