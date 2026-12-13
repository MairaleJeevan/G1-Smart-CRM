import { crmApi } from '../../api/client'
import { useCrmMutation } from '../../api/hooks'
import type { OpportunitySummary, Stage } from '../../api/schemas'

/** Moves a deal to a stage (OPP-12); a Lost stage needs a lost reason. */
export function useMoveStage() {
  return useCrmMutation({
    mutationFn: ({
      deal,
      stage,
      lostReason,
    }: {
      readonly deal: Pick<OpportunitySummary, 'id' | 'updated_at' | 'name'>
      readonly stage: Stage
      readonly lostReason?: string
    }) =>
      crmApi.opportunities.moveStage(deal.id, {
        stage_id: stage.id,
        lost_reason: lostReason ?? null,
        expected_updated_at: deal.updated_at,
      }),
    success: (result) =>
      result.data.stage.type === 'won'
        ? `${result.data.name} marked as won`
        : result.data.stage.type === 'lost'
          ? `${result.data.name} marked as lost`
          : `${result.data.name} moved to ${result.data.stage.name}`,
  })
}
