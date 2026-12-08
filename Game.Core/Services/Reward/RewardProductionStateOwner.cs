using System;
using System.Collections.Generic;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Game.Core.Contracts;
using Game.Core.Contracts.Cards;
using Game.Core.Contracts.Events;
using Game.Core.Contracts.Interfaces;
using Game.Core.Contracts.Offers;
using Game.Core.Contracts.Save;

namespace Game.Core.Services.Reward;

/// <summary>
/// Single authoritative owner for governed reward state, ADR-0032 offer locks,
/// two-boundary deterministic autosaves, and idempotent route transitions.
/// </summary>
/// <remarks>
/// ADR refs: ADR-0032.
/// Pure C# BCL-only implementation; never exposes mutable internal collections or direct setters.
/// </remarks>
public sealed class RewardProductionStateOwner
{
    public const string StateSchemaVersion = "newrouge.reward-state.v1";
    public const string BossSettlementRoute = "Settlement";
    public const string LockSavePointPrefix = "reward_lock:";
    public const string SettledSavePointPrefix = "reward_settled:";

    private static readonly string[] BlockedRecoveryOptions =
    {
        "ReturnToTitle",
        "StartNewRun",
    };

    private static readonly HashSet<string> AllowedEncounterTypes = new(StringComparer.Ordinal)
    {
        "combat",
        "event",
        "normal",
        "elite",
        "boss",
    };

    private static readonly HashSet<string> AllowedRngStreams = new(StringComparer.Ordinal)
    {
        RngStreamType.Run,
        RngStreamType.Combat,
        RngStreamType.Event,
        RngStreamType.Loot,
        RngStreamType.Shop,
        RngStreamType.Offer,
    };

    private static readonly JsonSerializerOptions SerializerOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        WriteIndented = false,
        Converters =
        {
            new JsonStringEnumConverter(),
        },
    };

    private readonly IOfferService _offerService;
    private readonly RewardRouteOwnershipService _routeOwner;
    private readonly Dictionary<string, RewardContextRecord> _contexts = new(StringComparer.Ordinal);

    public RewardProductionStateOwner(
        IOfferService? offerService = null,
        RewardRouteOwnershipService? routeOwner = null)
    {
        _offerService = offerService ?? new DeterministicOfferService();
        _routeOwner = routeOwner ?? new RewardRouteOwnershipService();
    }

    /// <summary>
    /// Projects an immutable read-only presentation snapshot for an existing context without mutating state.
    /// </summary>
    public RewardPresentationSnapshot? GetSnapshot(string offerContextId)
    {
        return TryGetSnapshot(offerContextId, out var snapshot) ? snapshot : null;
    }

    /// <summary>
    /// Attempts to project an immutable read-only presentation snapshot for an existing context.
    /// </summary>
    public bool TryGetSnapshot(string offerContextId, out RewardPresentationSnapshot? snapshot)
    {
        if (string.IsNullOrWhiteSpace(offerContextId))
        {
            snapshot = null;
            return false;
        }

        if (!_contexts.TryGetValue(offerContextId.Trim(), out var record))
        {
            snapshot = null;
            return false;
        }

        snapshot = BuildSnapshot(record);
        return true;
    }

    /// <summary>
    /// Returns an immutable defensive copy of all autosaves written for a reward context.
    /// </summary>
    public IReadOnlyList<AutosaveSnapshot> GetAutosaveHistory(string offerContextId)
    {
        if (string.IsNullOrWhiteSpace(offerContextId)
            || !_contexts.TryGetValue(offerContextId.Trim(), out var record))
        {
            return Array.AsReadOnly(Array.Empty<AutosaveSnapshot>());
        }

        return Array.AsReadOnly(record.AutosaveHistory.ToArray());
    }

    /// <summary>
    /// Returns the most recent persisted autosave snapshot for a reward context, if any.
    /// </summary>
    public AutosaveSnapshot? GetLatestAutosave(string offerContextId)
    {
        if (string.IsNullOrWhiteSpace(offerContextId)
            || !_contexts.TryGetValue(offerContextId.Trim(), out var record)
            || record.AutosaveHistory.Count == 0)
        {
            return null;
        }

        return record.AutosaveHistory[^1];
    }

    internal RewardEnterResult EnterAndLockOffers(
        string runId,
        string offerContextId,
        IReadOnlyList<OfferItem>? candidates,
        OfferProvenance? provenance,
        string encounterType,
        bool isBossEncounter,
        DateTimeOffset? timestampUtc)
    {
        if (string.IsNullOrWhiteSpace(runId))
        {
            return EnterFailure(RewardCommandErrorCodes.InvalidRunId, "Run id must be non-empty.");
        }

        if (string.IsNullOrWhiteSpace(offerContextId))
        {
            return EnterFailure(RewardCommandErrorCodes.InvalidContextId, "Offer context id must be non-empty.");
        }

        if (!TryNormalizeEncounterType(encounterType, out var normalizedEncounterType))
        {
            return EnterFailure(
                RewardCommandErrorCodes.InvalidEncounterType,
                $"Encounter type '{encounterType}' is not allowed for governed reward contexts.");
        }

        if (candidates is null || candidates.Count == 0)
        {
            return EnterFailure(RewardCommandErrorCodes.EmptyCandidates, "Offer candidates must contain at least one item.");
        }

        var validatedItems = ValidateAndCopyCandidates(candidates, out var candidateError);
        if (validatedItems is null)
        {
            return EnterFailure(RewardCommandErrorCodes.EmptyCandidates, candidateError ?? "Offer candidates are invalid.");
        }

        if (!IsValidProvenance(provenance, out var provenanceError))
        {
            return EnterFailure(RewardCommandErrorCodes.InvalidProvenance, provenanceError ?? "Offer provenance is invalid.");
        }

        var normalizedRunId = runId.Trim();
        var normalizedContextId = offerContextId.Trim();
        var effectiveIsBoss = isBossEncounter || normalizedEncounterType.StartsWith("boss", StringComparison.Ordinal);
        var now = timestampUtc ?? DateTimeOffset.UtcNow;

        if (_contexts.TryGetValue(normalizedContextId, out var existing))
        {
            if (!string.Equals(existing.RunId, normalizedRunId, StringComparison.Ordinal))
            {
                return EnterFailure(
                    RewardCommandErrorCodes.InvalidRunId,
                    $"Offer context '{normalizedContextId}' is owned by another run and cannot be re-entered by run '{normalizedRunId}'.");
            }

            var reEntrySnapshot = BuildSnapshot(existing);
            var reEntryPresented = new RewardOfferPresentedEvent(
                RunId: existing.RunId,
                OfferContextId: existing.OfferContextId,
                CandidateIds: reEntrySnapshot.DisplayOrder,
                DisplayOrder: reEntrySnapshot.DisplayOrder,
                PresentedAt: now);

            return new RewardEnterResult(
                IsSuccess: true,
                IsReEntry: true,
                ErrorCode: null,
                ErrorMessage: null,
                Snapshot: reEntrySnapshot,
                LockedEvent: null,
                PresentedEvent: reEntryPresented,
                AutosaveWritten: null);
        }

        var copiedProvenance = provenance! with { };
        var lockedRaw = _offerService.LockOffer(normalizedContextId, validatedItems, copiedProvenance, isLockedAtSavePoint: true);
        if (lockedRaw is null)
        {
            return EnterFailure(
                RewardCommandErrorCodes.EmptyCandidates,
                "Offer locking service returned a null lock snapshot.");
        }

        var lockedSnapshot = CreateDefensiveLockSnapshot(lockedRaw, timestampUtc ?? lockedRaw.LockedAt ?? now);
        if (lockedSnapshot.DisplayOrder.Count != validatedItems.Length
            || lockedSnapshot.StableIds.Count != validatedItems.Length
            || !lockedSnapshot.DisplayOrder.SequenceEqual(validatedItems.Select(static x => x.OfferItemId), StringComparer.Ordinal))
        {
            return EnterFailure(
                RewardCommandErrorCodes.EmptyCandidates,
                "Offer lock snapshot DisplayOrder or StableIds did not match validated candidates.");
        }

        var candidateViews = BuildCandidateViews(validatedItems, lockedSnapshot.StableIds);

        var record = new RewardContextRecord(
            runId: normalizedRunId,
            offerContextId: normalizedContextId,
            encounterType: normalizedEncounterType,
            isBossEncounter: effectiveIsBoss,
            candidates: candidateViews,
            offerLock: lockedSnapshot);

        // Legal ADR-0032 autosave boundary 1: initial OfferLockSnapshot lock on first display.
        record.AutosaveWriteCount = 1;
        var lockAutosave = BuildAutosaveSnapshot(record, $"{LockSavePointPrefix}{normalizedContextId}", now);
        record.AutosaveHistory.Add(lockAutosave);

        _contexts[normalizedContextId] = record;

        var presentationSnapshot = BuildSnapshot(record);
        var lockedEvent = new RewardOfferLockedEvent(
            RunId: normalizedRunId,
            OfferContextId: normalizedContextId,
            StableIds: presentationSnapshot.StableIds,
            DisplayOrder: presentationSnapshot.DisplayOrder,
            LockedAt: now);
        var presentedEvent = new RewardOfferPresentedEvent(
            RunId: normalizedRunId,
            OfferContextId: normalizedContextId,
            CandidateIds: presentationSnapshot.DisplayOrder,
            DisplayOrder: presentationSnapshot.DisplayOrder,
            PresentedAt: now);

        return new RewardEnterResult(
            IsSuccess: true,
            IsReEntry: false,
            ErrorCode: null,
            ErrorMessage: null,
            Snapshot: presentationSnapshot,
            LockedEvent: lockedEvent,
            PresentedEvent: presentedEvent,
            AutosaveWritten: lockAutosave);
    }

    internal RewardPresentationSnapshot? PreviewSelectionOrReturn(string offerContextId, int? highlightedIndex)
    {
        // Pure non-destructive highlight clear or uncommitted exit preview:
        // leaves OfferLockSnapshot, settlement status, writeback counts, autosaves, and RNG untouched.
        _ = highlightedIndex;
        return GetSnapshot(offerContextId);
    }

    internal RewardCommandResult Confirm(string offerContextId, int? selectedIndex, DateTimeOffset? timestampUtc)
    {
        if (string.IsNullOrWhiteSpace(offerContextId)
            || !_contexts.TryGetValue(offerContextId.Trim(), out var record))
        {
            return CommandFailure(
                RewardCommandErrorCodes.ContextNotFound,
                "Reward context does not exist.",
                snapshot: null);
        }

        if (record.SettlementStatus != RewardSettlementStatus.Unsettled)
        {
            record.LastRejectionCode = RewardCommandErrorCodes.AlreadySettled;
            return CommandFailure(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward context is already settled; duplicate submission rejected.",
                snapshot: BuildSnapshot(record));
        }

        if (selectedIndex is null)
        {
            record.LastRejectionCode = RewardCommandErrorCodes.MissingSelection;
            return CommandFailure(
                RewardCommandErrorCodes.MissingSelection,
                "A reward candidate must be selected before confirming.",
                snapshot: BuildSnapshot(record));
        }

        var index = selectedIndex.Value;
        if (index < 0 || index >= record.Candidates.Length)
        {
            record.LastRejectionCode = RewardCommandErrorCodes.IndexOutOfRange;
            return CommandFailure(
                RewardCommandErrorCodes.IndexOutOfRange,
                $"Selected index {index} is outside valid candidate range [0, {record.Candidates.Length - 1}].",
                snapshot: BuildSnapshot(record));
        }

        var now = timestampUtc ?? DateTimeOffset.UtcNow;
        var chosen = record.Candidates[index];
        record.SettlementStatus = RewardSettlementStatus.Claimed;
        record.SelectedIndex = chosen.Index;
        record.SelectedOfferItemId = chosen.OfferItemId;
        record.SelectedCardId = chosen.CardId;
        record.CommittedWritebackCount = 1;
        record.LastRejectionCode = null;

        var targetRoute = ResolveTargetRoute(record, "confirm");
        record.ResolvedNextRoute = targetRoute;

        // Legal ADR-0032 autosave boundary 2: single valid confirm settlement writeback.
        record.AutosaveWriteCount += 1;
        var settledAutosave = BuildAutosaveSnapshot(record, $"{SettledSavePointPrefix}{record.OfferContextId}", now);
        record.AutosaveHistory.Add(settledAutosave);

        var selectedEvent = new RewardOfferSelectedEvent(
            RunId: record.RunId,
            OfferContextId: record.OfferContextId,
            SelectedId: chosen.OfferItemId,
            SelectedIndex: chosen.Index,
            SelectedAt: now);

        return new RewardCommandResult(
            IsSuccess: true,
            WritebackCommitted: true,
            CardGranted: true,
            ErrorCode: null,
            ErrorMessage: null,
            TargetRoute: targetRoute,
            Snapshot: BuildSnapshot(record),
            SelectedEvent: selectedEvent,
            SkippedEvent: null,
            AutosaveWritten: settledAutosave);
    }

    internal RewardCommandResult Skip(string offerContextId, int? priorHighlightedIndex, DateTimeOffset? timestampUtc)
    {
        _ = priorHighlightedIndex;

        if (string.IsNullOrWhiteSpace(offerContextId)
            || !_contexts.TryGetValue(offerContextId.Trim(), out var record))
        {
            return CommandFailure(
                RewardCommandErrorCodes.ContextNotFound,
                "Reward context does not exist.",
                snapshot: null);
        }

        if (record.SettlementStatus != RewardSettlementStatus.Unsettled)
        {
            record.LastRejectionCode = RewardCommandErrorCodes.AlreadySettled;
            return CommandFailure(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward context is already settled; duplicate skip rejected.",
                snapshot: BuildSnapshot(record));
        }

        var now = timestampUtc ?? DateTimeOffset.UtcNow;
        record.SettlementStatus = RewardSettlementStatus.Skipped;
        record.SelectedIndex = null;
        record.SelectedOfferItemId = null;
        record.SelectedCardId = null;
        record.CommittedWritebackCount = 1;
        record.LastRejectionCode = null;

        var targetRoute = ResolveTargetRoute(record, "skip");
        record.ResolvedNextRoute = targetRoute;

        // Legal ADR-0032 autosave boundary 2: single valid skip settlement writeback.
        record.AutosaveWriteCount += 1;
        var settledAutosave = BuildAutosaveSnapshot(record, $"{SettledSavePointPrefix}{record.OfferContextId}", now);
        record.AutosaveHistory.Add(settledAutosave);

        var skippedEvent = new RewardOfferSkippedEvent(
            RunId: record.RunId,
            OfferContextId: record.OfferContextId,
            SkippedAt: now);

        return new RewardCommandResult(
            IsSuccess: true,
            WritebackCommitted: true,
            CardGranted: false,
            ErrorCode: null,
            ErrorMessage: null,
            TargetRoute: targetRoute,
            Snapshot: BuildSnapshot(record),
            SelectedEvent: null,
            SkippedEvent: skippedEvent,
            AutosaveWritten: settledAutosave);
    }

    internal RewardRouteReturnResult ResolveRouteReturn(string offerContextId, bool uncommittedPreview)
    {
        if (string.IsNullOrWhiteSpace(offerContextId)
            || !_contexts.TryGetValue(offerContextId.Trim(), out var record))
        {
            return new RewardRouteReturnResult(
                IsSuccess: false,
                TransitionCommitted: false,
                AlreadyTransitioned: false,
                IsUncommittedPreview: uncommittedPreview,
                TotalTransitions: 0,
                NextRoute: RewardRouteOwnershipService.RewardRoute,
                ErrorCode: RewardCommandErrorCodes.ContextNotFound,
                ErrorMessage: "Reward context does not exist.",
                Snapshot: null);
        }

        if (uncommittedPreview)
        {
            var previewNextRoute = record.SettlementStatus == RewardSettlementStatus.Unsettled
                ? RewardRouteOwnershipService.RewardRoute
                : (record.ResolvedNextRoute ?? ResolveTargetRoute(
                    record,
                    record.SettlementStatus == RewardSettlementStatus.Claimed ? "confirm" : "skip"));
            return new RewardRouteReturnResult(
                IsSuccess: true,
                TransitionCommitted: false,
                AlreadyTransitioned: record.RouteTransitionCount > 0,
                IsUncommittedPreview: true,
                TotalTransitions: record.RouteTransitionCount,
                NextRoute: previewNextRoute,
                ErrorCode: null,
                ErrorMessage: null,
                Snapshot: BuildSnapshot(record));
        }

        if (record.SettlementStatus == RewardSettlementStatus.Unsettled)
        {
            record.LastRejectionCode = RewardCommandErrorCodes.UnsettledRouteTransitionBlocked;
            return new RewardRouteReturnResult(
                IsSuccess: false,
                TransitionCommitted: false,
                AlreadyTransitioned: false,
                IsUncommittedPreview: false,
                TotalTransitions: 0,
                NextRoute: RewardRouteOwnershipService.RewardRoute,
                ErrorCode: RewardCommandErrorCodes.UnsettledRouteTransitionBlocked,
                ErrorMessage: "Cannot leave Reward before confirming or skipping.",
                Snapshot: BuildSnapshot(record));
        }

        var action = record.SettlementStatus == RewardSettlementStatus.Claimed ? "confirm" : "skip";
        var nextRoute = ResolveTargetRoute(record, action);

        if (record.RouteTransitionCount == 0)
        {
            record.RouteTransitionCount = 1;
            record.ResolvedNextRoute = nextRoute;
            return new RewardRouteReturnResult(
                IsSuccess: true,
                TransitionCommitted: true,
                AlreadyTransitioned: false,
                IsUncommittedPreview: false,
                TotalTransitions: 1,
                NextRoute: nextRoute,
                ErrorCode: null,
                ErrorMessage: null,
                Snapshot: BuildSnapshot(record));
        }

        return new RewardRouteReturnResult(
            IsSuccess: true,
            TransitionCommitted: false,
            AlreadyTransitioned: true,
            IsUncommittedPreview: false,
            TotalTransitions: record.RouteTransitionCount,
            NextRoute: record.ResolvedNextRoute ?? nextRoute,
            ErrorCode: null,
            ErrorMessage: null,
            Snapshot: BuildSnapshot(record));
    }

    internal RewardContinueValidationResult ValidateAndRestoreContinue(
        AutosaveSnapshot? autosave,
        DateTimeOffset? timestampUtc)
    {
        _ = timestampUtc;

        if (autosave is null || string.IsNullOrWhiteSpace(autosave.SchemaVersion))
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.Corrupt,
                RewardCommandErrorCodes.CorruptSave,
                "Persisted reward autosave snapshot is missing or has an empty schema version.");
        }

        if (!string.Equals(autosave.SchemaVersion, StateSchemaVersion, StringComparison.Ordinal))
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.VersionIncompatible,
                RewardCommandErrorCodes.VersionIncompatibleSave,
                $"Unsupported reward save schema version '{autosave.SchemaVersion}'. Expected '{StateSchemaVersion}'.");
        }

        if (string.IsNullOrWhiteSpace(autosave.StateJson))
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.Corrupt,
                RewardCommandErrorCodes.CorruptSave,
                "Persisted reward autosave JSON payload is empty.");
        }

        PersistedRewardState? payload;
        try
        {
            payload = JsonSerializer.Deserialize<PersistedRewardState>(autosave.StateJson, SerializerOptions);
        }
        catch (JsonException ex)
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.Corrupt,
                RewardCommandErrorCodes.CorruptSave,
                $"Persisted reward autosave JSON is corrupt: {ex.Message}");
        }

        if (payload is null)
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.Corrupt,
                RewardCommandErrorCodes.CorruptSave,
                "Persisted reward autosave JSON decoded to null.");
        }

        if (!ValidatePersistedPayload(autosave, payload, out var normalizedEncounterType, out var effectiveIsBoss, out var validationError))
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                validationError ?? "Persisted reward autosave failed semantic validation.");
        }

        if (_contexts.TryGetValue(payload.OfferContextId!, out var liveCtx)
            && !string.Equals(liveCtx.RunId, payload.RunId, StringComparison.Ordinal))
        {
            return ContinueBlocked(
                RewardContinueFailureCategory.ValidationFailed,
                RewardCommandErrorCodes.ValidationFailedSave,
                $"Persisted reward context '{payload.OfferContextId}' conflicts with live context owned by another run.");
        }

        var restoredLock = new OfferLockSnapshot(
            StableIds: Array.AsReadOnly(payload.StableIds!.ToArray()),
            DisplayOrder: Array.AsReadOnly(payload.DisplayOrder!.ToArray()),
            Provenance: payload.Provenance! with { },
            RngStream: payload.RngStream!,
            IsLockedAtSavePoint: payload.IsLockedAtSavePoint,
            LockedAt: payload.LockedAt);

        var restoredCandidates = payload.Candidates!
            .Select(static c => new RewardCandidateView(
                c.Index,
                c.OfferItemId,
                c.StableId,
                c.CardId,
                c.Form,
                c.Route,
                c.Rarity))
            .ToArray();

        var record = new RewardContextRecord(
            runId: payload.RunId!,
            offerContextId: payload.OfferContextId!,
            encounterType: normalizedEncounterType,
            isBossEncounter: effectiveIsBoss,
            candidates: restoredCandidates,
            offerLock: restoredLock)
        {
            SettlementStatus = payload.SettlementStatus,
            SelectedIndex = payload.SelectedIndex,
            SelectedOfferItemId = payload.SelectedOfferItemId,
            SelectedCardId = payload.SelectedCardId,
            CommittedWritebackCount = payload.CommittedWritebackCount,
            RouteTransitionCount = payload.RouteTransitionCount,
            ResolvedNextRoute = payload.ResolvedNextRoute,
            LastRejectionCode = null,
            AutosaveWriteCount = payload.AutosaveWriteCount,
        };

        // Record the loaded snapshot as existing history without writing any new autosave.
        record.AutosaveHistory.Add(autosave with { });
        _contexts[record.OfferContextId] = record;

        return new RewardContinueValidationResult(
            continueAllowed: true,
            failureCategory: RewardContinueFailureCategory.None,
            errorCode: null,
            errorMessage: null,
            gateDecision: new ContinueGateDecision(
                ContinueAvailable: true,
                EnterGameAllowed: true,
                ErrorMessage: null,
                StateAdvanced: false),
            loadValidation: new ContinueLoadValidationResult(
                ContinueAllowed: true,
                ErrorCode: null,
                ErrorMessage: null),
            recoveryOptions: Array.Empty<string>(),
            restoredSnapshot: BuildSnapshot(record));
    }

    private static bool TryNormalizeEncounterType(string? encounterType, out string normalized)
    {
        normalized = (encounterType ?? string.Empty).Trim().ToLowerInvariant();
        return AllowedEncounterTypes.Contains(normalized);
    }

    private static string MapToRouteEncounterType(string normalizedEncounterType)
    {
        return normalizedEncounterType is "normal" or "elite" or "boss"
            ? "combat"
            : normalizedEncounterType;
    }

    private string ResolveTargetRoute(RewardContextRecord record, string action)
    {
        var effectiveIsBoss = record.IsBossEncounter
            || record.EncounterType.StartsWith("boss", StringComparison.Ordinal);
        var routeEncounterType = MapToRouteEncounterType(record.EncounterType);
        var resolution = _routeOwner.ResolveEncounterCompletion(routeEncounterType, action);
        if (resolution.ResolveCount != 1)
        {
            throw new InvalidOperationException(
                $"Route owner did not resolve reward encounter '{record.EncounterType}' (mapped '{routeEncounterType}') for action '{action}'.");
        }

        return effectiveIsBoss ? BossSettlementRoute : resolution.RouteAfterRewardResolution;
    }

    private static RewardPresentationSnapshot BuildSnapshot(RewardContextRecord record)
    {
        return new RewardPresentationSnapshot(
            runId: record.RunId,
            offerContextId: record.OfferContextId,
            encounterType: record.EncounterType,
            isBossEncounter: record.IsBossEncounter,
            candidates: record.Candidates,
            stableIds: record.OfferLock.StableIds,
            displayOrder: record.OfferLock.DisplayOrder,
            provenance: record.OfferLock.Provenance,
            offerLock: record.OfferLock,
            settlementStatus: record.SettlementStatus,
            selectedIndex: record.SelectedIndex,
            selectedOfferItemId: record.SelectedOfferItemId,
            selectedCardId: record.SelectedCardId,
            committedWritebackCount: record.CommittedWritebackCount,
            routeTransitionCount: record.RouteTransitionCount,
            resolvedNextRoute: record.ResolvedNextRoute,
            lastRejectionCode: record.LastRejectionCode,
            autosaveWriteCount: record.AutosaveWriteCount);
    }

    private static AutosaveSnapshot BuildAutosaveSnapshot(
        RewardContextRecord record,
        string savePointId,
        DateTimeOffset savedAt)
    {
        var payload = new PersistedRewardState
        {
            RunId = record.RunId,
            OfferContextId = record.OfferContextId,
            EncounterType = record.EncounterType,
            IsBossEncounter = record.IsBossEncounter,
            Candidates = record.Candidates.ToArray(),
            StableIds = record.OfferLock.StableIds.ToArray(),
            DisplayOrder = record.OfferLock.DisplayOrder.ToArray(),
            Provenance = record.OfferLock.Provenance with { },
            RngStream = record.OfferLock.RngStream,
            IsLockedAtSavePoint = record.OfferLock.IsLockedAtSavePoint,
            LockedAt = record.OfferLock.LockedAt,
            SettlementStatus = record.SettlementStatus,
            SelectedIndex = record.SelectedIndex,
            SelectedOfferItemId = record.SelectedOfferItemId,
            SelectedCardId = record.SelectedCardId,
            CommittedWritebackCount = record.CommittedWritebackCount,
            RouteTransitionCount = record.RouteTransitionCount,
            ResolvedNextRoute = record.ResolvedNextRoute,
            AutosaveWriteCount = record.AutosaveWriteCount,
        };

        var stateJson = JsonSerializer.Serialize(payload, SerializerOptions);
        return new AutosaveSnapshot(
            RunId: record.RunId,
            SavePointId: savePointId,
            SchemaVersion: StateSchemaVersion,
            StateJson: stateJson,
            SavedAt: savedAt);
    }

    private static OfferItem[]? ValidateAndCopyCandidates(IReadOnlyList<OfferItem> candidates, out string? error)
    {
        var copied = new OfferItem[candidates.Count];
        var seenOfferItemIds = new HashSet<string>(StringComparer.Ordinal);
        for (var i = 0; i < candidates.Count; i++)
        {
            var item = candidates[i];
            if (item is null)
            {
                error = $"Offer candidate at index {i} must not be null.";
                return null;
            }

            if (string.IsNullOrWhiteSpace(item.OfferItemId))
            {
                error = $"Offer candidate at index {i} must have a non-empty OfferItemId.";
                return null;
            }

            if (string.IsNullOrWhiteSpace(item.CardId))
            {
                error = $"Offer candidate '{item.OfferItemId}' must have a non-empty CardId.";
                return null;
            }

            if (string.IsNullOrWhiteSpace(item.Rarity))
            {
                error = $"Offer candidate '{item.OfferItemId}' must have a non-empty Rarity.";
                return null;
            }

            if (!Enum.IsDefined(typeof(CardForm), item.Form))
            {
                error = $"Offer candidate '{item.OfferItemId}' has an invalid CardForm.";
                return null;
            }

            if (item.Route.HasValue && !Enum.IsDefined(typeof(UpgradeRoute), item.Route.Value))
            {
                error = $"Offer candidate '{item.OfferItemId}' has an invalid UpgradeRoute.";
                return null;
            }

            if (!seenOfferItemIds.Add(item.OfferItemId))
            {
                error = $"Duplicate OfferItemId '{item.OfferItemId}' is not allowed.";
                return null;
            }

            copied[i] = new OfferItem(
                OfferItemId: item.OfferItemId,
                CardId: item.CardId,
                Form: item.Form,
                Route: item.Route,
                Rarity: item.Rarity);
        }

        error = null;
        return copied;
    }

    private static bool IsValidProvenance(OfferProvenance? provenance, out string? error)
    {
        if (provenance is null)
        {
            error = "Offer provenance must not be null.";
            return false;
        }

        if (!Enum.IsDefined(typeof(OfferSourceType), provenance.SourceType))
        {
            error = "Offer provenance SourceType is invalid.";
            return false;
        }

        if (string.IsNullOrWhiteSpace(provenance.SourceId))
        {
            error = "Offer provenance SourceId must be non-empty.";
            return false;
        }

        if (string.IsNullOrWhiteSpace(provenance.NodeId))
        {
            error = "Offer provenance NodeId must be non-empty.";
            return false;
        }

        var streamCategory = ExtractStreamCategory(provenance.RngStream);
        if (string.IsNullOrWhiteSpace(streamCategory) || !AllowedRngStreams.Contains(streamCategory))
        {
            error = $"Unsupported rng_stream '{provenance.RngStream}'.";
            return false;
        }

        if (provenance.StreamPosition < 0)
        {
            error = "Offer provenance StreamPosition must be non-negative.";
            return false;
        }

        error = null;
        return true;
    }

    private static bool ValidatePersistedPayload(
        AutosaveSnapshot autosave,
        PersistedRewardState payload,
        out string normalizedEncounterType,
        out bool effectiveIsBoss,
        out string? error)
    {
        normalizedEncounterType = string.Empty;
        effectiveIsBoss = false;

        if (string.IsNullOrWhiteSpace(autosave.RunId)
            || string.IsNullOrWhiteSpace(payload.RunId)
            || !string.Equals(payload.RunId, payload.RunId.Trim(), StringComparison.Ordinal)
            || !string.Equals(autosave.RunId, payload.RunId, StringComparison.Ordinal))
        {
            error = "Persisted reward save RunId is missing, untrimmed, or mismatched.";
            return false;
        }

        if (string.IsNullOrWhiteSpace(payload.OfferContextId)
            || !string.Equals(payload.OfferContextId, payload.OfferContextId.Trim(), StringComparison.Ordinal))
        {
            error = "Persisted reward save OfferContextId is missing or untrimmed.";
            return false;
        }

        if (string.IsNullOrWhiteSpace(payload.EncounterType)
            || !TryNormalizeEncounterType(payload.EncounterType, out normalizedEncounterType)
            || !string.Equals(payload.EncounterType, normalizedEncounterType, StringComparison.Ordinal))
        {
            error = $"Persisted reward save EncounterType '{payload.EncounterType}' is invalid.";
            return false;
        }

        effectiveIsBoss = payload.IsBossEncounter
            || normalizedEncounterType.StartsWith("boss", StringComparison.Ordinal);

        if (payload.Candidates is null || payload.Candidates.Length == 0)
        {
            error = "Persisted reward save must contain at least one locked candidate.";
            return false;
        }

        if (payload.StableIds is null || payload.DisplayOrder is null
            || payload.StableIds.Length != payload.Candidates.Length
            || payload.DisplayOrder.Length != payload.Candidates.Length)
        {
            error = "Persisted reward save lock arrays do not match candidate count.";
            return false;
        }

        if (!IsValidProvenance(payload.Provenance, out var provError))
        {
            error = $"Persisted reward save provenance invalid: {provError}";
            return false;
        }

        if (string.IsNullOrWhiteSpace(payload.RngStream)
            || !string.Equals(payload.RngStream, payload.Provenance!.RngStream, StringComparison.Ordinal))
        {
            error = "Persisted reward save RngStream does not match provenance.";
            return false;
        }

        if (!payload.IsLockedAtSavePoint)
        {
            error = "Persisted reward save must have IsLockedAtSavePoint=true.";
            return false;
        }

        var stableSet = new HashSet<string>(payload.StableIds, StringComparer.Ordinal);
        var seenOfferIds = new HashSet<string>(StringComparer.Ordinal);
        var offerItems = new OfferItem[payload.Candidates.Length];
        for (var i = 0; i < payload.Candidates.Length; i++)
        {
            var candidate = payload.Candidates[i];
            if (candidate is null
                || candidate.Index != i
                || string.IsNullOrWhiteSpace(candidate.OfferItemId)
                || string.IsNullOrWhiteSpace(candidate.StableId)
                || string.IsNullOrWhiteSpace(candidate.CardId)
                || string.IsNullOrWhiteSpace(candidate.Rarity)
                || !Enum.IsDefined(typeof(CardForm), candidate.Form)
                || (candidate.Route.HasValue && !Enum.IsDefined(typeof(UpgradeRoute), candidate.Route.Value)))
            {
                error = $"Persisted reward candidate at index {i} is invalid.";
                return false;
            }

            if (!seenOfferIds.Add(candidate.OfferItemId))
            {
                error = $"Persisted reward save contains duplicate OfferItemId '{candidate.OfferItemId}'.";
                return false;
            }

            if (!string.Equals(payload.DisplayOrder[i], candidate.OfferItemId, StringComparison.Ordinal))
            {
                error = $"Persisted DisplayOrder[{i}] does not match candidate OfferItemId.";
                return false;
            }

            if (!stableSet.Contains(candidate.StableId))
            {
                error = $"Persisted candidate StableId '{candidate.StableId}' is not present in locked StableIds.";
                return false;
            }

            offerItems[i] = new OfferItem(
                OfferItemId: candidate.OfferItemId,
                CardId: candidate.CardId,
                Form: candidate.Form,
                Route: candidate.Route,
                Rarity: candidate.Rarity);
        }

        OfferLockSnapshot expectedLock;
        try
        {
            expectedLock = new DeterministicOfferService().LockOffer(
                payload.OfferContextId,
                offerItems,
                payload.Provenance!,
                isLockedAtSavePoint: true);
        }
        catch (Exception ex) when (ex is ArgumentException or InvalidOperationException)
        {
            error = $"Persisted reward save deterministic lock recomputation failed: {ex.Message}";
            return false;
        }

        if (!payload.StableIds.SequenceEqual(expectedLock.StableIds, StringComparer.Ordinal)
            || !payload.DisplayOrder.SequenceEqual(expectedLock.DisplayOrder, StringComparer.Ordinal))
        {
            error = "Persisted reward save StableIds or DisplayOrder failed deterministic recomputation.";
            return false;
        }

        var expectedViews = BuildCandidateViews(offerItems, expectedLock.StableIds);
        for (var i = 0; i < payload.Candidates.Length; i++)
        {
            if (!string.Equals(payload.Candidates[i].StableId, expectedViews[i].StableId, StringComparison.Ordinal))
            {
                error = $"Persisted candidate[{i}] StableId does not match recomputed deterministic StableId.";
                return false;
            }
        }

        if (!Enum.IsDefined(typeof(RewardSettlementStatus), payload.SettlementStatus))
        {
            error = "Persisted reward save has an unknown SettlementStatus.";
            return false;
        }

        var expectedLockSavePoint = $"{LockSavePointPrefix}{payload.OfferContextId}";
        var expectedSettledSavePoint = $"{SettledSavePointPrefix}{payload.OfferContextId}";
        var expectedSettledRoute = effectiveIsBoss ? BossSettlementRoute : RewardRouteOwnershipService.MapRoute;

        switch (payload.SettlementStatus)
        {
            case RewardSettlementStatus.Unsettled:
                if (!string.Equals(autosave.SavePointId, expectedLockSavePoint, StringComparison.Ordinal))
                {
                    error = "Unsettled reward save must originate from legal boundary 1 (reward_lock).";
                    return false;
                }

                if (payload.AutosaveWriteCount != 1
                    || payload.CommittedWritebackCount != 0
                    || payload.SelectedIndex is not null
                    || payload.SelectedOfferItemId is not null
                    || payload.SelectedCardId is not null
                    || payload.RouteTransitionCount != 0
                    || payload.ResolvedNextRoute is not null)
                {
                    error = "Unsettled reward save has inconsistent autosave, settlement, route, or transition counters.";
                    return false;
                }

                break;

            case RewardSettlementStatus.Claimed:
                if (!string.Equals(autosave.SavePointId, expectedSettledSavePoint, StringComparison.Ordinal))
                {
                    error = "Claimed reward save must originate from legal boundary 2 (reward_settled).";
                    return false;
                }

                if (payload.AutosaveWriteCount != 2
                    || payload.CommittedWritebackCount != 1
                    || payload.SelectedIndex is null
                    || payload.SelectedIndex.Value < 0
                    || payload.SelectedIndex.Value >= payload.Candidates.Length)
                {
                    error = "Claimed reward save must have AutosaveWriteCount==2, CommittedWritebackCount==1, and a valid SelectedIndex.";
                    return false;
                }

                var claimedCandidate = payload.Candidates[payload.SelectedIndex.Value];
                if (!string.Equals(payload.SelectedOfferItemId, claimedCandidate.OfferItemId, StringComparison.Ordinal)
                    || !string.Equals(payload.SelectedCardId, claimedCandidate.CardId, StringComparison.Ordinal))
                {
                    error = "Claimed reward save selection does not match the indexed locked candidate.";
                    return false;
                }

                if (payload.RouteTransitionCount is < 0 or > 1
                    || !string.Equals(payload.ResolvedNextRoute, expectedSettledRoute, StringComparison.Ordinal))
                {
                    error = "Claimed reward save RouteTransitionCount or ResolvedNextRoute is invalid.";
                    return false;
                }

                break;

            case RewardSettlementStatus.Skipped:
                if (!string.Equals(autosave.SavePointId, expectedSettledSavePoint, StringComparison.Ordinal))
                {
                    error = "Skipped reward save must originate from legal boundary 2 (reward_settled).";
                    return false;
                }

                if (payload.AutosaveWriteCount != 2
                    || payload.CommittedWritebackCount != 1
                    || payload.SelectedIndex is not null
                    || payload.SelectedOfferItemId is not null
                    || payload.SelectedCardId is not null
                    || payload.RouteTransitionCount is < 0 or > 1
                    || !string.Equals(payload.ResolvedNextRoute, expectedSettledRoute, StringComparison.Ordinal))
                {
                    error = "Skipped reward save has inconsistent autosave, selection, route, or writeback state.";
                    return false;
                }

                break;
        }

        error = null;
        return true;
    }

    private static OfferLockSnapshot CreateDefensiveLockSnapshot(OfferLockSnapshot raw, DateTimeOffset lockedAt)
    {
        return new OfferLockSnapshot(
            StableIds: Array.AsReadOnly((raw.StableIds ?? Array.Empty<string>()).ToArray()),
            DisplayOrder: Array.AsReadOnly((raw.DisplayOrder ?? Array.Empty<string>()).ToArray()),
            Provenance: raw.Provenance with { },
            RngStream: raw.RngStream,
            IsLockedAtSavePoint: raw.IsLockedAtSavePoint,
            LockedAt: lockedAt);
    }

    private static RewardCandidateView[] BuildCandidateViews(
        OfferItem[] items,
        IReadOnlyList<string> lockedStableIds)
    {
        var lockedSet = new HashSet<string>(lockedStableIds, StringComparer.Ordinal);
        var countByKey = new Dictionary<string, int>(StringComparer.Ordinal);
        var views = new RewardCandidateView[items.Length];

        for (var i = 0; i < items.Length; i++)
        {
            var item = items[i];
            var key = BuildCanonicalContentKey(item);
            countByKey.TryGetValue(key, out var sequence);
            countByKey[key] = sequence + 1;

            var computedStableId = $"offer_{ToDeterministicHash($"{key}#{sequence}")}";
            var resolvedStableId = lockedSet.Contains(computedStableId)
                ? computedStableId
                : (i < lockedStableIds.Count ? lockedStableIds[i] : computedStableId);

            views[i] = new RewardCandidateView(
                Index: i,
                OfferItemId: item.OfferItemId,
                StableId: resolvedStableId,
                CardId: item.CardId,
                Form: item.Form,
                Route: item.Route,
                Rarity: item.Rarity);
        }

        return views;
    }

    private static string BuildCanonicalContentKey(OfferItem candidate)
    {
        var route = candidate.Route?.ToString() ?? "none";
        return string.Join(
            "|",
            candidate.OfferItemId,
            candidate.CardId,
            candidate.Form.ToString(),
            route,
            candidate.Rarity);
    }

    private static string ToDeterministicHash(string input)
    {
        var bytes = Encoding.UTF8.GetBytes(input);
        var hash = SHA256.HashData(bytes);
        return Convert.ToHexString(hash).ToLowerInvariant()[..16];
    }

    private static string ExtractStreamCategory(string? streamName)
    {
        if (string.IsNullOrWhiteSpace(streamName))
        {
            return string.Empty;
        }

        var normalized = streamName.Trim().ToLowerInvariant();
        var parts = normalized.Split(new[] { '.', '/', ':' }, StringSplitOptions.RemoveEmptyEntries);
        return parts.Length == 0 ? normalized : parts[^1];
    }

    private static RewardEnterResult EnterFailure(string errorCode, string errorMessage)
    {
        return new RewardEnterResult(
            IsSuccess: false,
            IsReEntry: false,
            ErrorCode: errorCode,
            ErrorMessage: errorMessage,
            Snapshot: null,
            LockedEvent: null,
            PresentedEvent: null,
            AutosaveWritten: null);
    }

    private static RewardCommandResult CommandFailure(
        string errorCode,
        string errorMessage,
        RewardPresentationSnapshot? snapshot)
    {
        return new RewardCommandResult(
            IsSuccess: false,
            WritebackCommitted: false,
            CardGranted: false,
            ErrorCode: errorCode,
            ErrorMessage: errorMessage,
            TargetRoute: null,
            Snapshot: snapshot,
            SelectedEvent: null,
            SkippedEvent: null,
            AutosaveWritten: null);
    }

    private static RewardContinueValidationResult ContinueBlocked(
        RewardContinueFailureCategory category,
        string errorCode,
        string errorMessage)
    {
        return new RewardContinueValidationResult(
            continueAllowed: false,
            failureCategory: category,
            errorCode: errorCode,
            errorMessage: errorMessage,
            gateDecision: new ContinueGateDecision(
                ContinueAvailable: false,
                EnterGameAllowed: false,
                ErrorMessage: errorMessage,
                StateAdvanced: false),
            loadValidation: new ContinueLoadValidationResult(
                ContinueAllowed: false,
                ErrorCode: errorCode,
                ErrorMessage: errorMessage),
            recoveryOptions: BlockedRecoveryOptions,
            restoredSnapshot: null);
    }

    private sealed class RewardContextRecord
    {
        public RewardContextRecord(
            string runId,
            string offerContextId,
            string encounterType,
            bool isBossEncounter,
            RewardCandidateView[] candidates,
            OfferLockSnapshot offerLock)
        {
            RunId = runId;
            OfferContextId = offerContextId;
            EncounterType = encounterType;
            IsBossEncounter = isBossEncounter;
            Candidates = candidates;
            OfferLock = offerLock;
        }

        public string RunId { get; }

        public string OfferContextId { get; }

        public string EncounterType { get; }

        public bool IsBossEncounter { get; }

        public RewardCandidateView[] Candidates { get; }

        public OfferLockSnapshot OfferLock { get; }

        public RewardSettlementStatus SettlementStatus { get; set; } = RewardSettlementStatus.Unsettled;

        public int? SelectedIndex { get; set; }

        public string? SelectedOfferItemId { get; set; }

        public string? SelectedCardId { get; set; }

        public int CommittedWritebackCount { get; set; }

        public int RouteTransitionCount { get; set; }

        public string? ResolvedNextRoute { get; set; }

        public string? LastRejectionCode { get; set; }

        public int AutosaveWriteCount { get; set; }

        public List<AutosaveSnapshot> AutosaveHistory { get; } = new();
    }

    private sealed class PersistedRewardState
    {
        public string? RunId { get; set; }

        public string? OfferContextId { get; set; }

        public string? EncounterType { get; set; }

        public bool IsBossEncounter { get; set; }

        public RewardCandidateView[]? Candidates { get; set; }

        public string[]? StableIds { get; set; }

        public string[]? DisplayOrder { get; set; }

        public OfferProvenance? Provenance { get; set; }

        public string? RngStream { get; set; }

        public bool IsLockedAtSavePoint { get; set; }

        public DateTimeOffset? LockedAt { get; set; }

        public RewardSettlementStatus SettlementStatus { get; set; }

        public int? SelectedIndex { get; set; }

        public string? SelectedOfferItemId { get; set; }

        public string? SelectedCardId { get; set; }

        public int CommittedWritebackCount { get; set; }

        public int RouteTransitionCount { get; set; }

        public string? ResolvedNextRoute { get; set; }

        public int AutosaveWriteCount { get; set; }
    }
}
