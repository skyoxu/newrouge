using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Linq;
using Game.Core.Contracts.Cards;
using Game.Core.Contracts.Events;
using Game.Core.Contracts.Offers;
using Game.Core.Contracts.Save;

namespace Game.Core.Services.Reward;

/// <summary>
/// Authoritative settlement lifecycle for a single reward context.
/// </summary>
public enum RewardSettlementStatus
{
    Unsettled = 0,
    Claimed = 1,
    Skipped = 2,
}

/// <summary>
/// Deterministic fail-closed classification for Continue load validation.
/// </summary>
public enum RewardContinueFailureCategory
{
    None = 0,
    Corrupt = 1,
    VersionIncompatible = 2,
    ValidationFailed = 3,
}

/// <summary>
/// Canonical machine-readable rejection codes for governed reward commands.
/// </summary>
public static class RewardCommandErrorCodes
{
    public const string InvalidRunId = "INVALID_RUN_ID";
    public const string InvalidContextId = "INVALID_CONTEXT_ID";
    public const string InvalidEncounterType = "INVALID_ENCOUNTER_TYPE";
    public const string EmptyCandidates = "EMPTY_CANDIDATES";
    public const string InvalidProvenance = "INVALID_PROVENANCE";
    public const string ContextNotFound = "CONTEXT_NOT_FOUND";
    public const string MissingSelection = "MISSING_SELECTION";
    public const string IndexOutOfRange = "INDEX_OUT_OF_RANGE";
    public const string AlreadySettled = "ALREADY_SETTLED";
    public const string UnsettledRouteTransitionBlocked = "UNSETTLED_ROUTE_TRANSITION_BLOCKED";
    public const string CorruptSave = "CORRUPT_SAVE";
    public const string VersionIncompatibleSave = "VERSION_INCOMPATIBLE_SAVE";
    public const string ValidationFailedSave = "VALIDATION_FAILED_SAVE";
}

/// <summary>
/// Immutable view of one locked reward candidate projected for presentation.
/// </summary>
public sealed record RewardCandidateView(
    int Index,
    string OfferItemId,
    string StableId,
    string CardId,
    CardForm Form,
    UpgradeRoute? Route,
    string Rarity
);

/// <summary>
/// Immutable, deeply read-only presentation snapshot for a single reward context.
/// </summary>
/// <remarks>
/// ADR refs: ADR-0032.
/// All collection properties are backed by defensive <see cref="ReadOnlyCollection{T}"/> copies.
/// </remarks>
public sealed class RewardPresentationSnapshot
{
    public RewardPresentationSnapshot(
        string runId,
        string offerContextId,
        string encounterType,
        bool isBossEncounter,
        IEnumerable<RewardCandidateView> candidates,
        IEnumerable<string> stableIds,
        IEnumerable<string> displayOrder,
        OfferProvenance provenance,
        OfferLockSnapshot offerLock,
        RewardSettlementStatus settlementStatus,
        int? selectedIndex,
        string? selectedOfferItemId,
        string? selectedCardId,
        int committedWritebackCount,
        int routeTransitionCount,
        string? resolvedNextRoute,
        string? lastRejectionCode,
        int autosaveWriteCount)
    {
        ArgumentNullException.ThrowIfNull(candidates);
        ArgumentNullException.ThrowIfNull(stableIds);
        ArgumentNullException.ThrowIfNull(displayOrder);
        ArgumentNullException.ThrowIfNull(provenance);
        ArgumentNullException.ThrowIfNull(offerLock);

        var candidateCopy = candidates.ToArray();
        var stableCopy = stableIds.ToArray();
        var orderCopy = displayOrder.ToArray();
        var lockStableCopy = (offerLock.StableIds ?? Array.Empty<string>()).ToArray();
        var lockOrderCopy = (offerLock.DisplayOrder ?? Array.Empty<string>()).ToArray();

        RunId = runId;
        OfferContextId = offerContextId;
        EncounterType = encounterType;
        IsBossEncounter = isBossEncounter;
        Candidates = Array.AsReadOnly(candidateCopy);
        StableIds = Array.AsReadOnly(stableCopy);
        DisplayOrder = Array.AsReadOnly(orderCopy);
        Provenance = provenance with { };
        OfferLock = new OfferLockSnapshot(
            StableIds: Array.AsReadOnly(lockStableCopy),
            DisplayOrder: Array.AsReadOnly(lockOrderCopy),
            Provenance: offerLock.Provenance with { },
            RngStream: offerLock.RngStream,
            IsLockedAtSavePoint: offerLock.IsLockedAtSavePoint,
            LockedAt: offerLock.LockedAt);
        SettlementStatus = settlementStatus;
        SelectedIndex = selectedIndex;
        SelectedOfferItemId = selectedOfferItemId;
        SelectedCardId = selectedCardId;
        CommittedWritebackCount = committedWritebackCount;
        RouteTransitionCount = routeTransitionCount;
        ResolvedNextRoute = resolvedNextRoute;
        LastRejectionCode = lastRejectionCode;
        AutosaveWriteCount = autosaveWriteCount;
    }

    public string RunId { get; }

    public string OfferContextId { get; }

    public string EncounterType { get; }

    public bool IsBossEncounter { get; }

    public IReadOnlyList<RewardCandidateView> Candidates { get; }

    public IReadOnlyList<string> StableIds { get; }

    public IReadOnlyList<string> DisplayOrder { get; }

    public OfferProvenance Provenance { get; }

    public OfferLockSnapshot OfferLock { get; }

    public RewardSettlementStatus SettlementStatus { get; }

    public int? SelectedIndex { get; }

    public string? SelectedOfferItemId { get; }

    public string? SelectedCardId { get; }

    public int CommittedWritebackCount { get; }

    public int RouteTransitionCount { get; }

    public string? ResolvedNextRoute { get; }

    public string? LastRejectionCode { get; }

    public int AutosaveWriteCount { get; }
}

/// <summary>
/// Result of entering a reward context and locking or restoring its offers.
/// </summary>
public sealed record RewardEnterResult(
    bool IsSuccess,
    bool IsReEntry,
    string? ErrorCode,
    string? ErrorMessage,
    RewardPresentationSnapshot? Snapshot,
    RewardOfferLockedEvent? LockedEvent,
    RewardOfferPresentedEvent? PresentedEvent,
    AutosaveSnapshot? AutosaveWritten
);

/// <summary>
/// Result of a governed confirm or skip settlement command.
/// </summary>
public sealed record RewardCommandResult(
    bool IsSuccess,
    bool WritebackCommitted,
    bool CardGranted,
    string? ErrorCode,
    string? ErrorMessage,
    string? TargetRoute,
    RewardPresentationSnapshot? Snapshot,
    RewardOfferSelectedEvent? SelectedEvent,
    RewardOfferSkippedEvent? SkippedEvent,
    AutosaveSnapshot? AutosaveWritten
);

/// <summary>
/// Result of resolving or previewing route return from the standalone Reward boundary.
/// </summary>
public sealed record RewardRouteReturnResult(
    bool IsSuccess,
    bool TransitionCommitted,
    bool AlreadyTransitioned,
    bool IsUncommittedPreview,
    int TotalTransitions,
    string NextRoute,
    string? ErrorCode,
    string? ErrorMessage,
    RewardPresentationSnapshot? Snapshot
);

/// <summary>
/// Fail-closed validation and restore decision for a persisted reward Continue autosave.
/// </summary>
public sealed class RewardContinueValidationResult
{
    public RewardContinueValidationResult(
        bool continueAllowed,
        RewardContinueFailureCategory failureCategory,
        string? errorCode,
        string? errorMessage,
        ContinueGateDecision gateDecision,
        ContinueLoadValidationResult loadValidation,
        IEnumerable<string> recoveryOptions,
        RewardPresentationSnapshot? restoredSnapshot)
    {
        ArgumentNullException.ThrowIfNull(gateDecision);
        ArgumentNullException.ThrowIfNull(loadValidation);
        ArgumentNullException.ThrowIfNull(recoveryOptions);

        ContinueAllowed = continueAllowed;
        FailureCategory = failureCategory;
        ErrorCode = errorCode;
        ErrorMessage = errorMessage;
        GateDecision = gateDecision;
        LoadValidation = loadValidation;
        RecoveryOptions = Array.AsReadOnly(recoveryOptions.ToArray());
        RestoredSnapshot = restoredSnapshot;
    }

    public bool ContinueAllowed { get; }

    public RewardContinueFailureCategory FailureCategory { get; }

    public string? ErrorCode { get; }

    public string? ErrorMessage { get; }

    public ContinueGateDecision GateDecision { get; }

    public ContinueLoadValidationResult LoadValidation { get; }

    public IReadOnlyList<string> RecoveryOptions { get; }

    public RewardPresentationSnapshot? RestoredSnapshot { get; }
}
