using System;
using System.Collections.Generic;
using Game.Core.Contracts.Offers;
using Game.Core.Contracts.Save;

namespace Game.Core.Services.Reward;

/// <summary>
/// Controlled production command facade for standalone Reward claim, skip,
/// offer locking, non-destructive preview, idempotent route return, and Continue validation.
/// </summary>
/// <remarks>
/// ADR refs: ADR-0032.
/// Delegates exclusively to <see cref="RewardProductionStateOwner"/> with zero Godot dependencies,
/// zero *ForTest production backdoors, and zero destructive cancel commands.
/// </remarks>
public sealed class RewardProductionCommandService
{
    private readonly RewardProductionStateOwner _stateOwner;

    public RewardProductionCommandService(RewardProductionStateOwner? stateOwner = null)
    {
        _stateOwner = stateOwner ?? new RewardProductionStateOwner();
    }

    /// <summary>
    /// Authoritative single state owner backing this command facade.
    /// </summary>
    public RewardProductionStateOwner StateOwner => _stateOwner;

    /// <summary>
    /// Enters a reward context, locking offers at legal autosave boundary 1 on first entry
    /// and restoring identical locked offers on re-entry with zero resampling or disk rewrite.
    /// </summary>
    public RewardEnterResult EnterAndLockOffers(
        string runId,
        string offerContextId,
        IReadOnlyList<OfferItem> candidates,
        OfferProvenance provenance,
        string encounterType = "combat",
        bool isBossEncounter = false,
        DateTimeOffset? timestampUtc = null)
    {
        return _stateOwner.EnterAndLockOffers(
            runId: runId,
            offerContextId: offerContextId,
            candidates: candidates,
            provenance: provenance,
            encounterType: encounterType,
            isBossEncounter: isBossEncounter,
            timestampUtc: timestampUtc);
    }

    /// <summary>
    /// Projects the immutable read-only presentation snapshot with zero writes and zero RNG advancement.
    /// </summary>
    public RewardPresentationSnapshot? GetPresentationSnapshot(string offerContextId)
    {
        return _stateOwner.GetSnapshot(offerContextId);
    }

    /// <summary>
    /// Non-destructive highlight clear or uncommitted exit preview leaving locked offers,
    /// settlement state, autosaves, and RNG provenance completely unchanged.
    /// </summary>
    public RewardPresentationSnapshot? PreviewSelectionOrReturn(
        string offerContextId,
        int? highlightedIndex = null)
    {
        return _stateOwner.PreviewSelectionOrReturn(offerContextId, highlightedIndex);
    }

    /// <summary>
    /// Commits exact 1 reward-claim writeback at legal autosave boundary 2 for an unsettled valid selection,
    /// or deterministically rejects missing/out-of-range/post-settlement submissions with zero mutation.
    /// </summary>
    public RewardCommandResult Confirm(
        string offerContextId,
        int? selectedIndex,
        DateTimeOffset? timestampUtc = null)
    {
        return _stateOwner.Confirm(offerContextId, selectedIndex, timestampUtc);
    }

    /// <summary>
    /// Permanently forfeits an unsettled reward with exact 1 skipped writeback and zero card grant,
    /// succeeding identically regardless of any local highlight or incidental index.
    /// </summary>
    public RewardCommandResult Skip(
        string offerContextId,
        int? priorHighlightedIndex = null,
        DateTimeOffset? timestampUtc = null)
    {
        return _stateOwner.Skip(offerContextId, priorHighlightedIndex, timestampUtc);
    }

    /// <summary>
    /// Resolves exact 1 idempotent route transition for a settled reward context (Map or Boss Settlement),
    /// supports non-destructive uncommitted preview, and blocks unsettled non-preview route transitions.
    /// </summary>
    public RewardRouteReturnResult ResolveRouteReturn(
        string offerContextId,
        bool uncommittedPreview = false)
    {
        return _stateOwner.ResolveRouteReturn(offerContextId, uncommittedPreview);
    }

    /// <summary>
    /// Validates a persisted reward autosave fail-closed without modifying caller data or disk files,
    /// restoring identical locked offer state on success or returning exact failure category and recovery options.
    /// </summary>
    public RewardContinueValidationResult ValidateAndRestoreContinue(
        AutosaveSnapshot? autosave,
        DateTimeOffset? timestampUtc = null)
    {
        return _stateOwner.ValidateAndRestoreContinue(autosave, timestampUtc);
    }
}
