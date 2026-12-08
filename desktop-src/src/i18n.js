// The page's strings that name a place or a noun the two Desktop shells word differently. Classic
// says Scheduled jobs, messaging channels and the gateway; the redesigned shell says Routines, chat
// apps and Hermes. MESSAGES is what classic reads; REDESIGN holds only the strings it rewords.
export const MESSAGES = {
  en: {
    deliverLocal: 'Hermes only (Scheduled jobs)',
    deliverAll: 'All connected messaging channels',
    watchNote:
      'A Hermes scheduled job runs each check: one short model call using your default model. The first check records what is already there, so you only hear about new things. Manage it here or in Scheduled jobs.',
    jobsUnavailable: 'Scheduled jobs unavailable:',
    backendTail: 'in config.yaml, then restart the gateway.'
  }
}

export const REDESIGN = {
  en: {
    deliverLocal: 'Hermes only (Routines)',
    deliverAll: 'All connected chat apps',
    watchNote:
      'A Hermes routine runs each check: one short model call using your default model. The first check records what is already there, so you only hear about new things. Manage it here or in Routines.',
    jobsUnavailable: 'Routines unavailable:',
    backendTail: 'in config.yaml, then restart Hermes.'
  }
}

export function registerStrings(ctx) {
  if (!ctx.i18n?.register) return
  ctx.i18n.register(MESSAGES, { redesign: REDESIGN })
}
