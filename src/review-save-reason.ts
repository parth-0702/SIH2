/** Explicit disable reasons for the doctor review Save button (mirrors DoctorReviewPanel). */

export function reviewSaveDisabledReason(state: {
  busy: boolean;
  generating: boolean;
  selectedOption: string;
  draftStale: boolean;
  approved: boolean;
}): string {
  if (state.busy) return 'Saving in progress';
  if (state.generating) return 'Wait for draft generation to finish';
  if (state.selectedOption && state.draftStale) {
    return 'Generate and apply a new draft — clinical context changed';
  }
  // handleSubmit returns early when a draft is applied but the approval checkbox is unticked
  if (state.selectedOption && !state.approved) {
    return 'Tick approval to save';
  }
  return '';
}

export function isReviewSaveDisabled(state: {
  busy: boolean;
  generating: boolean;
  selectedOption: string;
  draftStale: boolean;
  approved: boolean;
}): boolean {
  return state.busy
    || state.generating
    || Boolean(state.selectedOption && state.draftStale)
    || Boolean(state.selectedOption && !state.approved);
}
