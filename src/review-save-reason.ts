/** Explicit disable reasons for the doctor review Save button (mirrors DoctorReviewPanel). */

export function reviewSaveDisabledReason(state: {
  busy: boolean;
  generating: boolean;
  selectedOption: string;
  draftStale: boolean;
}): string {
  if (state.busy) return 'Saving in progress';
  if (state.generating) return 'Wait for draft generation to finish';
  if (state.selectedOption && state.draftStale) {
    return 'Generate and apply a new draft — clinical context changed';
  }
  return '';
}

export function isReviewSaveDisabled(state: {
  busy: boolean;
  generating: boolean;
  selectedOption: string;
  draftStale: boolean;
}): boolean {
  return state.busy || state.generating || Boolean(state.selectedOption && state.draftStale);
}
