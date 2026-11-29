using System;
using System.Collections.Generic;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using Game.Core.Contracts;
using Game.Core.Contracts.Cards;
using Game.Core.Contracts.Offers;
using Game.Core.Services;
using Game.Core.Services.Reward;
using Godot;

namespace Game.Godot.Scripts.Reward;

/// <summary>
/// Godot RefCounted bridge owning a single authoritative <see cref="RewardProductionStateOwner"/>
/// and <see cref="RewardProductionCommandService"/> for standalone Reward sessions.
/// </summary>
/// <remarks>
/// Eliminates mutable GDScript dictionary state authority by projecting deep-copied immutable
/// Godot snapshots on every read and routing all claim, skip, preview, and route-return mutations
/// through governed Game.Core commands.
/// </remarks>
[GlobalClass]
public partial class RewardProductionSessionBridge : RefCounted
{
    public const string MapScenePath = "res://Game.Godot/Scenes/Map/Map.tscn";
    public const string RewardScenePath = "res://Game.Godot/Scenes/Reward.tscn";
    public const string SettlementScenePath = "res://Game.Godot/Scenes/Settlement.tscn";

    private enum EntryResolutionState
    {
        Unresolved = 0,
        Claimed = 1,
        Skipped = 2,
    }

    private sealed class RewardCardRecord
    {
        public string Id { get; init; } = string.Empty;
        public string NameKey { get; init; } = string.Empty;
        public string DescriptionKey { get; init; } = string.Empty;
        public string Name { get; init; } = string.Empty;
        public string Description { get; init; } = string.Empty;
        public string DisplayName { get; init; } = string.Empty;
        public string DisplayDescription { get; init; } = string.Empty;
        public string ArtPath { get; init; } = string.Empty;
        public string Form { get; init; } = "Base";
        public string Rarity { get; init; } = "Common";
        public bool Selectable { get; init; } = true;
        public string Source { get; init; } = "shared-card-pool";
        public int OfferIndex { get; init; }
    }

    private sealed class RewardEntryRecord
    {
        public string EntryId { get; init; } = string.Empty;
        public string RewardType { get; init; } = string.Empty;
        public string Title { get; init; } = string.Empty;
        public string Tooltip { get; init; } = string.Empty;
        public string IconPath { get; init; } = string.Empty;
        public Dictionary<string, object?> Config { get; init; } = new(StringComparer.Ordinal);
        public List<RewardCardRecord> Cards { get; init; } = new();
        public string CardChoiceContextId { get; set; } = string.Empty;
        public OfferItem[] OfferItems { get; set; } = Array.Empty<OfferItem>();
        public EntryResolutionState ResolutionState { get; set; } = EntryResolutionState.Unresolved;

        public bool IsCardChoice => RewardType.EndsWith("_card_choice", StringComparison.Ordinal);
    }

    private sealed class RewardSessionRecord
    {
        public string RunId { get; init; } = string.Empty;
        public string ContextId { get; init; } = string.Empty;
        public string EncounterType { get; init; } = "normal";
        public bool IsBossEncounter { get; init; }
        public int FloorIndex { get; init; } = 1;
        public string RewardPoolId { get; init; } = string.Empty;
        public string Source { get; init; } = "shared-card-pool";
        public string PrimaryCardRewardType { get; init; } = string.Empty;
        public OfferProvenance Provenance { get; init; } = null!;
        public OfferItem[] PrimaryOfferItems { get; init; } = Array.Empty<OfferItem>();
        public List<RewardEntryRecord> Entries { get; init; } = new();
        public List<RewardCardRecord> LegacyOffers { get; init; } = new();
        public int ClaimWritebackCount { get; set; }
        public int SkipWritebackCount { get; set; }
        public int? LastPreviewSelectedIndex { get; set; }
    }

    private readonly Dictionary<string, RewardSessionRecord> _sessions = new(StringComparer.Ordinal);

    public RewardProductionStateOwner StateOwner { get; private set; }

    public RewardProductionCommandService CommandService { get; private set; }

    public RewardProductionSessionBridge()
    {
        StateOwner = new RewardProductionStateOwner();
        CommandService = new RewardProductionCommandService(StateOwner);
    }

    public bool HasSession(string contextId)
    {
        var key = NormalizeText(contextId);
        return !string.IsNullOrEmpty(key) && _sessions.ContainsKey(key);
    }

    public void StartNewRunSession()
    {
        _sessions.Clear();
        StateOwner = new RewardProductionStateOwner();
        CommandService = new RewardProductionCommandService(StateOwner);
    }

    public void ResetForTest()
    {
        StartNewRunSession();
    }

    public global::Godot.Collections.Dictionary EnterRewardSession(
        string runId,
        string contextId,
        global::Godot.Collections.Array entries,
        global::Godot.Collections.Array legacyOffers,
        string encounterType,
        bool isBossEncounter,
        int floorIndex,
        string rewardPoolId)
    {
        var normalizedRunId = NormalizeText(runId);
        if (string.IsNullOrEmpty(normalizedRunId))
        {
            normalizedRunId = "run-default";
        }

        var normalizedContextId = NormalizeText(contextId);
        if (string.IsNullOrEmpty(normalizedContextId))
        {
            return FailureResult(RewardCommandErrorCodes.InvalidContextId, "Reward context id must be non-empty.");
        }

        if (_sessions.TryGetValue(normalizedContextId, out var existing))
        {
            if (!string.Equals(existing.RunId, normalizedRunId, StringComparison.Ordinal))
            {
                return FailureResult(
                    RewardCommandErrorCodes.InvalidRunId,
                    $"Offer context '{normalizedContextId}' is owned by another run.");
            }

            var reEntry = CommandService.EnterAndLockOffers(
                existing.RunId,
                existing.ContextId,
                existing.PrimaryOfferItems,
                existing.Provenance,
                existing.EncounterType,
                existing.IsBossEncounter);
            if (!reEntry.IsSuccess)
            {
                return FailureResult(
                    reEntry.ErrorCode ?? RewardCommandErrorCodes.ContextNotFound,
                    reEntry.ErrorMessage ?? "Failed to re-enter locked reward session.");
            }

            return new global::Godot.Collections.Dictionary
            {
                { "ok", true },
                { "is_reentry", true },
                { "context_id", normalizedContextId },
                { "error_code", string.Empty },
                { "error_message", string.Empty },
                { "snapshot", GetImmutableSceneSnapshot(normalizedContextId) },
            };
        }

        var normalizedEncounterType = NormalizeEncounterType(encounterType, isBossEncounter);
        var effectiveIsBoss = isBossEncounter
            || string.Equals(normalizedEncounterType, "boss", StringComparison.Ordinal)
            || normalizedContextId.Contains(":boss", StringComparison.OrdinalIgnoreCase);

        var parsedEntries = ParseEntries(entries);
        var parsedLegacyOffers = ParseCards(legacyOffers);
        var primaryCardEntry = SelectPrimaryCardChoiceEntry(parsedEntries);

        var provenance = new OfferProvenance(
            SourceType: string.Equals(normalizedEncounterType, "event", StringComparison.Ordinal)
                ? OfferSourceType.Event
                : OfferSourceType.Reward,
            SourceId: string.IsNullOrWhiteSpace(rewardPoolId) ? normalizedContextId : rewardPoolId.Trim(),
            Act: 1,
            Floor: Math.Max(1, floorIndex),
            NodeId: normalizedContextId,
            Difficulty: 0,
            RngStream: RngStreamType.Offer,
            StreamPosition: ComputeDeterministicStreamPosition(normalizedContextId));

        OfferItem[] primaryItems;
        if (primaryCardEntry is not null && primaryCardEntry.Cards.Count > 0)
        {
            primaryCardEntry.CardChoiceContextId = normalizedContextId;
            primaryItems = BuildOfferItems(primaryCardEntry.RewardType, primaryCardEntry.Cards);
            primaryCardEntry.OfferItems = primaryItems;
        }
        else if (parsedLegacyOffers.Count > 0)
        {
            primaryItems = BuildOfferItems("legacy_card_choice", parsedLegacyOffers);
        }
        else
        {
            var syntheticType = parsedEntries.Count > 0 ? parsedEntries[0].RewardType : "reward_entry";
            primaryItems = new[]
            {
                new OfferItem(
                    OfferItemId: $"entry::{syntheticType}:0",
                    CardId: $"reward.entry.{syntheticType}",
                    Form: CardForm.Base,
                    Route: null,
                    Rarity: "Common"),
            };
        }

        var enterResult = CommandService.EnterAndLockOffers(
            normalizedRunId,
            normalizedContextId,
            primaryItems,
            provenance,
            normalizedEncounterType,
            effectiveIsBoss);
        if (!enterResult.IsSuccess)
        {
            return FailureResult(
                enterResult.ErrorCode ?? RewardCommandErrorCodes.EmptyCandidates,
                enterResult.ErrorMessage ?? "Failed to enter and lock reward offers.");
        }

        foreach (var entry in parsedEntries)
        {
            if (!entry.IsCardChoice || entry == primaryCardEntry || entry.Cards.Count == 0)
            {
                continue;
            }

            var subContextId = $"{normalizedContextId}::{entry.RewardType}";
            var subItems = BuildOfferItems(entry.RewardType, entry.Cards);
            entry.CardChoiceContextId = subContextId;
            entry.OfferItems = subItems;
            var subEnter = CommandService.EnterAndLockOffers(
                normalizedRunId,
                subContextId,
                subItems,
                provenance,
                normalizedEncounterType,
                effectiveIsBoss);
            if (!subEnter.IsSuccess)
            {
                return FailureResult(
                    subEnter.ErrorCode ?? RewardCommandErrorCodes.EmptyCandidates,
                    subEnter.ErrorMessage ?? $"Failed to lock secondary card offer '{entry.RewardType}'.");
            }
        }

        var session = new RewardSessionRecord
        {
            RunId = normalizedRunId,
            ContextId = normalizedContextId,
            EncounterType = normalizedEncounterType,
            IsBossEncounter = effectiveIsBoss,
            FloorIndex = Math.Max(1, floorIndex),
            RewardPoolId = NormalizeText(rewardPoolId),
            Source = "shared-card-pool",
            PrimaryCardRewardType = primaryCardEntry?.RewardType ?? string.Empty,
            Provenance = provenance,
            PrimaryOfferItems = primaryItems,
            Entries = parsedEntries,
            LegacyOffers = parsedLegacyOffers,
        };
        _sessions[normalizedContextId] = session;

        return new global::Godot.Collections.Dictionary
        {
            { "ok", true },
            { "is_reentry", false },
            { "context_id", normalizedContextId },
            { "error_code", string.Empty },
            { "error_message", string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(normalizedContextId) },
        };
    }

    public global::Godot.Collections.Dictionary GetImmutableSceneSnapshot(string contextId)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return new global::Godot.Collections.Dictionary();
        }

        var coreSnapshot = CommandService.GetPresentationSnapshot(key);
        var activeCardEntry = FindFirstUnresolvedCardChoiceEntry(session);
        var activeCardSnap = activeCardEntry is not null && !string.IsNullOrEmpty(activeCardEntry.CardChoiceContextId)
            ? CommandService.GetPresentationSnapshot(activeCardEntry.CardChoiceContextId) ?? coreSnapshot
            : coreSnapshot;
        var unresolvedEntries = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        var allEntries = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var entry in session.Entries)
        {
            allEntries.Add(BuildGodotEntryDictionary(entry));
            if (entry.ResolutionState == EntryResolutionState.Unresolved)
            {
                unresolvedEntries.Add(BuildGodotEntryDictionary(entry));
            }
        }

        var lockedCardsSource = ResolveLockedDisplayCards(session);
        var offersArray = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var card in lockedCardsSource)
        {
            offersArray.Add(BuildGodotCardDictionary(card));
        }

        var displayOrder = new global::Godot.Collections.Array<string>();
        var stableIds = new global::Godot.Collections.Array<string>();
        if (activeCardSnap is not null)
        {
            foreach (var item in activeCardSnap.DisplayOrder)
            {
                displayOrder.Add(item);
            }

            foreach (var sid in activeCardSnap.StableIds)
            {
                stableIds.Add(sid);
            }
        }

        var allResolved = AreAllEntriesResolved(session);
        var isSettled = allResolved
            && coreSnapshot is not null
            && coreSnapshot.SettlementStatus != RewardSettlementStatus.Unsettled;

        return new global::Godot.Collections.Dictionary
        {
            { "context_id", session.ContextId },
            { "act_id", 1 },
            { "encounter_type", session.EncounterType },
            { "is_boss_encounter", session.IsBossEncounter },
            { "floor", session.FloorIndex },
            { "reward_pool_id", session.RewardPoolId },
            { "source", session.Source },
            { "settlement_status", coreSnapshot?.SettlementStatus.ToString() ?? RewardSettlementStatus.Unsettled.ToString() },
            { "is_settled", isSettled },
            { "all_entries_resolved", allResolved },
            { "selected_index", activeCardSnap?.SelectedIndex ?? session.LastPreviewSelectedIndex ?? -1 },
            { "primary_card_reward_type", session.PrimaryCardRewardType },
            { "claim_writeback_count", session.ClaimWritebackCount },
            { "skip_writeback_count", session.SkipWritebackCount },
            { "committed_writeback_count", coreSnapshot?.CommittedWritebackCount ?? 0 },
            { "route_transition_count", coreSnapshot?.RouteTransitionCount ?? 0 },
            { "autosave_write_count", coreSnapshot?.AutosaveWriteCount ?? 0 },
            { "rng_stream", coreSnapshot?.Provenance.RngStream ?? session.Provenance.RngStream },
            { "stream_position", coreSnapshot?.Provenance.StreamPosition ?? session.Provenance.StreamPosition },
            { "display_order", displayOrder },
            { "stable_ids", stableIds },
            { "entries", unresolvedEntries },
            { "all_entries", allEntries },
            { "offers", offersArray },
        };
    }

    /// <summary>
    /// Returns a fresh deep-copied payload preserving the full initial locked offer view for
    /// legacy test compatibility without exposing any mutable internal collections.
    /// </summary>
    public global::Godot.Collections.Dictionary GetLockedOfferPayloadSnapshot(string contextId)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return new global::Godot.Collections.Dictionary();
        }

        var allEntries = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var entry in session.Entries)
        {
            allEntries.Add(BuildGodotEntryDictionary(entry));
        }

        var legacyOffers = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        foreach (var card in session.LegacyOffers)
        {
            legacyOffers.Add(BuildGodotCardDictionary(card));
        }

        return new global::Godot.Collections.Dictionary
        {
            { "context_id", session.ContextId },
            { "act_id", 1 },
            { "encounter_type", session.EncounterType },
            { "floor", session.FloorIndex },
            { "reward_pool_id", session.RewardPoolId },
            { "entries", allEntries },
            { "offers", legacyOffers },
            { "source", session.Source },
        };
    }

    public global::Godot.Collections.Dictionary PreviewSelection(string contextId, int candidateIndex)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(RewardCommandErrorCodes.AlreadySettled, "Reward session is already settled.");
        }

        var activeCardEntry = FindFirstUnresolvedCardChoiceEntry(session);
        if (activeCardEntry is null)
        {
            return FailureResult(RewardCommandErrorCodes.AlreadySettled, "No unresolved card choice entry remains.");
        }

        if (candidateIndex < -1 || candidateIndex >= activeCardEntry.Cards.Count)
        {
            return FailureResult(
                RewardCommandErrorCodes.IndexOutOfRange,
                $"Preview index {candidateIndex} is out of valid range [0, {activeCardEntry.Cards.Count - 1}].");
        }

        var targetContextId = string.IsNullOrEmpty(activeCardEntry.CardChoiceContextId)
            ? session.ContextId
            : activeCardEntry.CardChoiceContextId;
        var previewSnapshot = CommandService.PreviewSelectionOrReturn(
            targetContextId,
            candidateIndex >= 0 ? candidateIndex : null);
        if (previewSnapshot is null)
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward offer context not found.");
        }

        if (previewSnapshot.SettlementStatus != RewardSettlementStatus.Unsettled)
        {
            return FailureResult(RewardCommandErrorCodes.AlreadySettled, "Card choice context is already settled.");
        }

        session.LastPreviewSelectedIndex = candidateIndex >= 0 ? candidateIndex : null;
        var selectedCardId = candidateIndex >= 0 ? activeCardEntry.Cards[candidateIndex].Id : string.Empty;
        var selectedCardName = candidateIndex >= 0 ? activeCardEntry.Cards[candidateIndex].DisplayName : string.Empty;

        return new global::Godot.Collections.Dictionary
        {
            { "ok", true },
            { "selected_index", candidateIndex },
            { "selected_card_id", selectedCardId },
            { "selected_card_name", selectedCardName },
            { "writeback_committed", false },
            { "route_transition_committed", false },
            { "error_code", string.Empty },
            { "error_message", string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(key) },
        };
    }

    public global::Godot.Collections.Dictionary ConfirmCardEntry(
        string contextId,
        string rewardType,
        int candidateIndex,
        bool legacyAutoSkipRemainingEntries = false)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate confirm rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var targetEntry = ResolveCardEntry(session, rewardType);
        if (targetEntry is null)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Requested card choice reward entry is unavailable or already settled.",
                GetImmutableSceneSnapshot(key));
        }

        if (targetEntry.ResolutionState != EntryResolutionState.Unresolved)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                $"Reward entry '{targetEntry.RewardType}' is already resolved.",
                GetImmutableSceneSnapshot(key));
        }

        if (targetEntry.Cards.Count == 0
            || (targetEntry != SelectPrimaryCardChoiceEntry(session.Entries)
                && string.IsNullOrEmpty(targetEntry.CardChoiceContextId)))
        {
            return FailureResult(
                RewardCommandErrorCodes.EmptyCandidates,
                "Card choice entry has no locked candidates.",
                GetImmutableSceneSnapshot(key));
        }

        var targetContextId = string.IsNullOrEmpty(targetEntry.CardChoiceContextId)
            ? session.ContextId
            : targetEntry.CardChoiceContextId;
        var cmdResult = CommandService.Confirm(
            targetContextId,
            candidateIndex >= 0 ? candidateIndex : null);
        if (!cmdResult.IsSuccess || !cmdResult.WritebackCommitted || cmdResult.Snapshot is null)
        {
            return FailureResult(
                cmdResult.ErrorCode ?? RewardCommandErrorCodes.MissingSelection,
                cmdResult.ErrorMessage ?? "Reward confirm rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var grantedCardId = cmdResult.Snapshot.SelectedCardId
            ?? (candidateIndex >= 0 && candidateIndex < cmdResult.Snapshot.Candidates.Count
                ? cmdResult.Snapshot.Candidates[candidateIndex].CardId
                : string.Empty);

        targetEntry.ResolutionState = EntryResolutionState.Claimed;
        session.ClaimWritebackCount += 1;
        session.LastPreviewSelectedIndex = null;

        if (legacyAutoSkipRemainingEntries)
        {
            MarkRemainingEntriesSkipped(session, -1);
        }

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "confirm",
            rewardType: targetEntry.RewardType,
            grantedCardId: grantedCardId,
            selectedIndex: candidateIndex,
            goldDelta: 0,
            consumableId: string.Empty,
            relicId: string.Empty,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary ClaimNonCardEntry(string contextId, string rewardType)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate claim rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var normalizedType = NormalizeText(rewardType);
        var entry = session.Entries.FirstOrDefault(
            e => string.Equals(e.RewardType, normalizedType, StringComparison.Ordinal));
        if (entry is null || entry.IsCardChoice)
        {
            return FailureResult(
                RewardCommandErrorCodes.ContextNotFound,
                $"Non-card reward entry '{normalizedType}' was not found.",
                GetImmutableSceneSnapshot(key));
        }

        if (entry.ResolutionState != EntryResolutionState.Unresolved)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                $"Reward entry '{normalizedType}' is already resolved.",
                GetImmutableSceneSnapshot(key));
        }

        var goldDelta = 0;
        var consumableId = string.Empty;
        var relicId = string.Empty;

        if (string.Equals(normalizedType, "gold", StringComparison.Ordinal))
        {
            goldDelta = ReadConfigInt(entry.Config, "amount", 0);
        }
        else if (string.Equals(normalizedType, "consumable", StringComparison.Ordinal))
        {
            consumableId = ReadConfigString(entry.Config, "item_id");
        }
        else if (string.Equals(normalizedType, "relic", StringComparison.Ordinal))
        {
            relicId = ReadConfigString(entry.Config, "relic_id");
        }

        entry.ResolutionState = EntryResolutionState.Claimed;
        session.ClaimWritebackCount += 1;

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "confirm",
            rewardType: normalizedType,
            grantedCardId: string.Empty,
            selectedIndex: -1,
            goldDelta: goldDelta,
            consumableId: consumableId,
            relicId: relicId,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary SkipRewardEntry(
        string contextId,
        string rewardType,
        int priorHighlightedIndex = -1)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate skip rejected.",
                GetImmutableSceneSnapshot(key));
        }

        var normalizedType = NormalizeText(rewardType);
        RewardEntryRecord? entry = string.IsNullOrEmpty(normalizedType)
            ? FindFirstUnresolvedCardChoiceEntry(session)
            : session.Entries.FirstOrDefault(e => string.Equals(e.RewardType, normalizedType, StringComparison.Ordinal));
        if (entry is null)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "No matching unresolved reward entry exists to skip.",
                GetImmutableSceneSnapshot(key));
        }

        if (entry.ResolutionState != EntryResolutionState.Unresolved)
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                $"Reward entry '{entry.RewardType}' is already resolved.",
                GetImmutableSceneSnapshot(key));
        }

        if (entry.IsCardChoice && !string.IsNullOrEmpty(entry.CardChoiceContextId))
        {
            var cmdRes = CommandService.Skip(
                entry.CardChoiceContextId,
                priorHighlightedIndex >= 0 ? priorHighlightedIndex : null);
            if (!cmdRes.IsSuccess)
            {
                return FailureResult(
                    cmdRes.ErrorCode ?? RewardCommandErrorCodes.AlreadySettled,
                    cmdRes.ErrorMessage ?? "Reward skip rejected.",
                    GetImmutableSceneSnapshot(key));
            }
        }

        entry.ResolutionState = EntryResolutionState.Skipped;
        session.SkipWritebackCount += 1;
        session.LastPreviewSelectedIndex = null;

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "skip",
            rewardType: entry.RewardType,
            grantedCardId: string.Empty,
            selectedIndex: -1,
            goldDelta: 0,
            consumableId: string.Empty,
            relicId: string.Empty,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary SkipAllRemainingEntries(
        string contextId,
        int priorHighlightedIndex = -1)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return FailureResult(RewardCommandErrorCodes.ContextNotFound, "Reward context does not exist.");
        }

        if (AreAllEntriesResolved(session))
        {
            return FailureResult(
                RewardCommandErrorCodes.AlreadySettled,
                "Reward session is already settled; duplicate skip-all rejected.",
                GetImmutableSceneSnapshot(key));
        }

        MarkRemainingEntriesSkipped(session, priorHighlightedIndex);

        var primarySnap = CommandService.GetPresentationSnapshot(session.ContextId);
        if (primarySnap is not null && primarySnap.SettlementStatus == RewardSettlementStatus.Unsettled)
        {
            var skipRes = CommandService.Skip(
                session.ContextId,
                priorHighlightedIndex >= 0 ? priorHighlightedIndex : null);
            if (!skipRes.IsSuccess)
            {
                return FailureResult(
                    skipRes.ErrorCode ?? RewardCommandErrorCodes.AlreadySettled,
                    skipRes.ErrorMessage ?? "Failed to skip reward session.",
                    GetImmutableSceneSnapshot(key));
            }
        }

        session.SkipWritebackCount += 1;
        session.LastPreviewSelectedIndex = null;

        var routeOutcome = FinalizeRouteIfAllEntriesResolved(session);
        return BuildOutcomeDictionary(
            ok: true,
            action: "skip_all",
            rewardType: string.Empty,
            grantedCardId: string.Empty,
            selectedIndex: -1,
            goldDelta: 0,
            consumableId: string.Empty,
            relicId: string.Empty,
            writebackCommitted: true,
            routeOutcome: routeOutcome,
            session: session);
    }

    public global::Godot.Collections.Dictionary RequestRouteReturn(string contextId, bool uncommittedPreview)
    {
        var key = NormalizeText(contextId);
        if (string.IsNullOrEmpty(key) || !_sessions.TryGetValue(key, out var session))
        {
            return new global::Godot.Collections.Dictionary
            {
                { "ok", false },
                { "writeback_committed", false },
                { "transition_committed", false },
                { "route_transition_committed", false },
                { "already_transitioned", false },
                { "is_uncommitted_preview", uncommittedPreview },
                { "total_transitions", 0 },
                { "next_route", RewardRouteOwnershipService.RewardRoute },
                { "scene_path", RewardScenePath },
                { "error_code", RewardCommandErrorCodes.ContextNotFound },
                { "error_message", "Reward context does not exist." },
            };
        }

        if (!AreAllEntriesResolved(session))
        {
            if (uncommittedPreview)
            {
                return new global::Godot.Collections.Dictionary
                {
                    { "ok", true },
                    { "is_uncommitted_preview", true },
                    { "transition_committed", false },
                    { "route_transition_committed", false },
                    { "writeback_committed", false },
                    { "already_transitioned", false },
                    { "total_transitions", 0 },
                    { "next_route", RewardRouteOwnershipService.RewardRoute },
                    { "scene_path", RewardScenePath },
                    { "is_boss_encounter", session.IsBossEncounter },
                    { "error_code", string.Empty },
                    { "error_message", string.Empty },
                    { "snapshot", GetImmutableSceneSnapshot(key) },
                };
            }

            return new global::Godot.Collections.Dictionary
            {
                { "ok", false },
                { "is_uncommitted_preview", false },
                { "transition_committed", false },
                { "route_transition_committed", false },
                { "writeback_committed", false },
                { "already_transitioned", false },
                { "total_transitions", 0 },
                { "next_route", RewardRouteOwnershipService.RewardRoute },
                { "scene_path", RewardScenePath },
                { "is_boss_encounter", session.IsBossEncounter },
                { "error_code", RewardCommandErrorCodes.UnsettledRouteTransitionBlocked },
                { "error_message", "Cannot leave Reward while unresolved reward entries remain." },
                { "snapshot", GetImmutableSceneSnapshot(key) },
            };
        }

        var result = CommandService.ResolveRouteReturn(session.ContextId, uncommittedPreview);
        return new global::Godot.Collections.Dictionary
        {
            { "ok", result.IsSuccess },
            { "writeback_committed", false },
            { "transition_committed", result.TransitionCommitted },
            { "route_transition_committed", result.TransitionCommitted },
            { "already_transitioned", result.AlreadyTransitioned },
            { "is_uncommitted_preview", result.IsUncommittedPreview },
            { "total_transitions", result.TotalTransitions },
            { "next_route", result.NextRoute },
            { "scene_path", MapRouteToScenePath(result.NextRoute) },
            { "is_boss_encounter", session.IsBossEncounter },
            { "error_code", result.ErrorCode ?? string.Empty },
            { "error_message", result.ErrorMessage ?? string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(key) },
        };
    }

    private void MarkRemainingEntriesSkipped(RewardSessionRecord session, int priorHighlightedIndex)
    {
        foreach (var entry in session.Entries)
        {
            if (entry.ResolutionState != EntryResolutionState.Unresolved)
            {
                continue;
            }

            if (entry.IsCardChoice && !string.IsNullOrEmpty(entry.CardChoiceContextId))
            {
                var subSnap = CommandService.GetPresentationSnapshot(entry.CardChoiceContextId);
                if (subSnap is not null && subSnap.SettlementStatus == RewardSettlementStatus.Unsettled)
                {
                    CommandService.Skip(
                        entry.CardChoiceContextId,
                        priorHighlightedIndex >= 0 ? priorHighlightedIndex : null);
                }
            }

            entry.ResolutionState = EntryResolutionState.Skipped;
        }
    }

    private (bool TransitionCommitted, string NextRoute, string ScenePath, int TotalTransitions) FinalizeRouteIfAllEntriesResolved(
        RewardSessionRecord session)
    {
        if (!AreAllEntriesResolved(session))
        {
            var currentSnap = CommandService.GetPresentationSnapshot(session.ContextId);
            return (false, RewardRouteOwnershipService.RewardRoute, RewardScenePath, currentSnap?.RouteTransitionCount ?? 0);
        }

        var primarySnap = CommandService.GetPresentationSnapshot(session.ContextId);
        if (primarySnap is not null && primarySnap.SettlementStatus == RewardSettlementStatus.Unsettled)
        {
            CommandService.Skip(session.ContextId);
        }

        var routeRes = CommandService.ResolveRouteReturn(session.ContextId, uncommittedPreview: false);
        var scenePath = MapRouteToScenePath(routeRes.NextRoute);
        return (routeRes.TransitionCommitted, routeRes.NextRoute, scenePath, routeRes.TotalTransitions);
    }

    private global::Godot.Collections.Dictionary BuildOutcomeDictionary(
        bool ok,
        string action,
        string rewardType,
        string grantedCardId,
        int selectedIndex,
        int goldDelta,
        string consumableId,
        string relicId,
        bool writebackCommitted,
        (bool TransitionCommitted, string NextRoute, string ScenePath, int TotalTransitions) routeOutcome,
        RewardSessionRecord session)
    {
        return new global::Godot.Collections.Dictionary
        {
            { "ok", ok },
            { "action", action },
            { "context_id", session.ContextId },
            { "reward_type", rewardType },
            { "granted_card_id", grantedCardId },
            { "selected_index", selectedIndex },
            { "gold_delta", goldDelta },
            { "consumable_id", consumableId },
            { "relic_id", relicId },
            { "writeback_committed", writebackCommitted },
            { "route_transition_committed", routeOutcome.TransitionCommitted },
            { "next_route", routeOutcome.NextRoute },
            { "scene_path", routeOutcome.ScenePath },
            { "is_boss_encounter", session.IsBossEncounter },
            { "all_entries_resolved", AreAllEntriesResolved(session) },
            { "claim_writeback_count", session.ClaimWritebackCount },
            { "skip_writeback_count", session.SkipWritebackCount },
            { "route_transition_count", routeOutcome.TotalTransitions },
            { "error_code", string.Empty },
            { "error_message", string.Empty },
            { "snapshot", GetImmutableSceneSnapshot(session.ContextId) },
        };
    }

    private static global::Godot.Collections.Dictionary FailureResult(
        string errorCode,
        string errorMessage,
        global::Godot.Collections.Dictionary? snapshot = null)
    {
        var dict = new global::Godot.Collections.Dictionary
        {
            { "ok", false },
            { "error_code", errorCode },
            { "error_message", errorMessage },
            { "writeback_committed", false },
            { "route_transition_committed", false },
            { "granted_card_id", string.Empty },
            { "gold_delta", 0 },
            { "consumable_id", string.Empty },
            { "relic_id", string.Empty },
            { "next_route", RewardRouteOwnershipService.RewardRoute },
            { "scene_path", RewardScenePath },
        };
        if (snapshot is not null)
        {
            dict["snapshot"] = snapshot;
        }

        return dict;
    }

    private static string MapRouteToScenePath(string nextRoute)
    {
        if (string.Equals(nextRoute, RewardProductionStateOwner.BossSettlementRoute, StringComparison.Ordinal))
        {
            return SettlementScenePath;
        }

        if (string.Equals(nextRoute, RewardRouteOwnershipService.MapRoute, StringComparison.Ordinal))
        {
            return MapScenePath;
        }

        return RewardScenePath;
    }

    private static bool AreAllEntriesResolved(RewardSessionRecord session)
    {
        if (session.Entries.Count == 0)
        {
            return true;
        }

        return session.Entries.All(static e => e.ResolutionState != EntryResolutionState.Unresolved);
    }

    private static RewardEntryRecord? SelectPrimaryCardChoiceEntry(List<RewardEntryRecord> entries)
    {
        RewardEntryRecord? fallback = null;
        foreach (var entry in entries)
        {
            if (!entry.IsCardChoice)
            {
                continue;
            }

            if (entry.Cards.Count >= 3)
            {
                return entry;
            }

            fallback ??= entry;
        }

        return fallback;
    }

    private static RewardEntryRecord? FindFirstUnresolvedCardChoiceEntry(RewardSessionRecord session)
    {
        RewardEntryRecord? fallback = null;
        foreach (var entry in session.Entries)
        {
            if (!entry.IsCardChoice || entry.ResolutionState != EntryResolutionState.Unresolved)
            {
                continue;
            }

            if (entry.Cards.Count >= 3)
            {
                return entry;
            }

            fallback ??= entry;
        }

        return fallback;
    }

    private static RewardEntryRecord? ResolveCardEntry(RewardSessionRecord session, string rewardType)
    {
        var normalizedType = NormalizeText(rewardType);
        if (string.IsNullOrEmpty(normalizedType))
        {
            return FindFirstUnresolvedCardChoiceEntry(session);
        }

        return session.Entries.FirstOrDefault(
            e => e.IsCardChoice && string.Equals(e.RewardType, normalizedType, StringComparison.Ordinal));
    }

    private static List<RewardCardRecord> ResolveLockedDisplayCards(RewardSessionRecord session)
    {
        var firstUnresolved = FindFirstUnresolvedCardChoiceEntry(session);
        if (firstUnresolved is not null)
        {
            return firstUnresolved.Cards;
        }

        return new List<RewardCardRecord>();
    }

    private static OfferItem[] BuildOfferItems(string prefix, List<RewardCardRecord> cards)
    {
        var items = new OfferItem[cards.Count];
        for (var i = 0; i < cards.Count; i++)
        {
            var card = cards[i];
            var cardId = string.IsNullOrWhiteSpace(card.Id) ? $"card.unknown.{i}" : card.Id;
            items[i] = new OfferItem(
                OfferItemId: $"{prefix}:{i}:{cardId}",
                CardId: cardId,
                Form: ParseCardForm(card.Form),
                Route: null,
                Rarity: string.IsNullOrWhiteSpace(card.Rarity) ? "Common" : card.Rarity);
        }

        return items;
    }

    private static CardForm ParseCardForm(string rawForm)
    {
        if (Enum.TryParse<CardForm>(rawForm, ignoreCase: true, out var parsed)
            && Enum.IsDefined(typeof(CardForm), parsed))
        {
            return parsed;
        }

        return CardForm.Base;
    }

    private static string NormalizeEncounterType(string encounterType, bool isBossEncounter)
    {
        if (isBossEncounter)
        {
            return "boss";
        }

        var normalized = NormalizeText(encounterType).ToLowerInvariant();
        return normalized switch
        {
            "combat" => "normal",
            "normal" => "normal",
            "elite" => "elite",
            "boss" => "boss",
            "event" => "event",
            _ => "normal",
        };
    }

    private static long ComputeDeterministicStreamPosition(string contextId)
    {
        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(contextId));
        var value = BitConverter.ToUInt32(hash, 0) & 0x7FFFFFFFu;
        return value;
    }

    private static List<RewardEntryRecord> ParseEntries(global::Godot.Collections.Array? source)
    {
        var list = new List<RewardEntryRecord>();
        if (source is null)
        {
            return list;
        }

        foreach (var item in source)
        {
            if (item.VariantType != Variant.Type.Dictionary)
            {
                continue;
            }

            var dict = item.AsGodotDictionary();
            var rewardType = ReadDictString(dict, "reward_type");
            if (string.IsNullOrEmpty(rewardType))
            {
                continue;
            }

            var entryId = ReadDictString(dict, "entry_id");
            if (string.IsNullOrEmpty(entryId))
            {
                entryId = rewardType;
            }

            var config = ReadPlainConfig(dict, "config");
            var cards = ReadCardsFromEntry(dict);

            list.Add(new RewardEntryRecord
            {
                EntryId = entryId,
                RewardType = rewardType,
                Title = ReadDictString(dict, "title"),
                Tooltip = ReadDictString(dict, "tooltip"),
                IconPath = ReadDictString(dict, "icon_path"),
                Config = config,
                Cards = cards,
            });
        }

        return list;
    }

    private static List<RewardCardRecord> ReadCardsFromEntry(global::Godot.Collections.Dictionary entry)
    {
        if (!entry.ContainsKey("cards"))
        {
            return new List<RewardCardRecord>();
        }

        var cardsVar = entry["cards"];
        if (cardsVar.VariantType != Variant.Type.Array)
        {
            return new List<RewardCardRecord>();
        }

        return ParseCards(cardsVar.AsGodotArray());
    }

    private static List<RewardCardRecord> ParseCards(global::Godot.Collections.Array? source)
    {
        var list = new List<RewardCardRecord>();
        if (source is null)
        {
            return list;
        }

        var idx = 0;
        foreach (var item in source)
        {
            if (item.VariantType != Variant.Type.Dictionary)
            {
                continue;
            }

            idx++;
            list.Add(ParseSingleCard(item.AsGodotDictionary(), idx));
        }

        return list;
    }

    private static RewardCardRecord ParseSingleCard(global::Godot.Collections.Dictionary dict, int defaultIndex)
    {
        var id = ReadDictString(dict, "id");
        var name = ReadDictString(dict, "name");
        var description = ReadDictString(dict, "description");
        var displayName = ReadDictString(dict, "display_name");
        if (string.IsNullOrEmpty(displayName))
        {
            displayName = name;
        }

        var displayDescription = ReadDictString(dict, "display_description");
        if (string.IsNullOrEmpty(displayDescription))
        {
            displayDescription = description;
        }

        var offerIndex = ReadDictInt(dict, "offer_index", defaultIndex);
        return new RewardCardRecord
        {
            Id = id,
            NameKey = ReadDictString(dict, "name_key", $"{id}.name"),
            DescriptionKey = ReadDictString(dict, "description_key", $"{id}.description"),
            Name = name,
            Description = description,
            DisplayName = displayName,
            DisplayDescription = displayDescription,
            ArtPath = ReadDictString(dict, "art_path"),
            Form = ReadDictString(dict, "form", "Base"),
            Rarity = ReadDictString(dict, "rarity", "Common"),
            Selectable = ReadDictBool(dict, "selectable", true),
            Source = ReadDictString(dict, "source", "shared-card-pool"),
            OfferIndex = offerIndex,
        };
    }

    private static global::Godot.Collections.Dictionary BuildGodotEntryDictionary(RewardEntryRecord entry)
    {
        var configDict = new global::Godot.Collections.Dictionary();
        foreach (var pair in entry.Config)
        {
            configDict[pair.Key] = ConvertObjectToVariant(pair.Value);
        }

        var dict = new global::Godot.Collections.Dictionary
        {
            { "entry_id", entry.EntryId },
            { "reward_type", entry.RewardType },
            { "title", entry.Title },
            { "tooltip", entry.Tooltip },
            { "icon_path", entry.IconPath },
            { "config", configDict },
        };

        if (entry.IsCardChoice)
        {
            var cardsArr = new global::Godot.Collections.Array();
            foreach (var card in entry.Cards)
            {
                cardsArr.Add(BuildGodotCardDictionary(card));
            }

            dict["cards"] = cardsArr;
        }

        return dict;
    }

    private static global::Godot.Collections.Dictionary BuildGodotCardDictionary(RewardCardRecord card)
    {
        return new global::Godot.Collections.Dictionary
        {
            { "id", card.Id },
            { "name_key", card.NameKey },
            { "description_key", card.DescriptionKey },
            { "name", card.Name },
            { "description", card.Description },
            { "display_name", card.DisplayName },
            { "display_description", card.DisplayDescription },
            { "art_path", card.ArtPath },
            { "form", card.Form },
            { "selectable", card.Selectable },
            { "source", card.Source },
            { "offer_index", card.OfferIndex },
        };
    }

    private static Dictionary<string, object?> ReadPlainConfig(global::Godot.Collections.Dictionary source, string key)
    {
        var result = new Dictionary<string, object?>(StringComparer.Ordinal);
        if (!source.ContainsKey(key))
        {
            return result;
        }

        var val = source[key];
        if (val.VariantType != Variant.Type.Dictionary)
        {
            return result;
        }

        var dict = val.AsGodotDictionary();
        foreach (var pair in dict)
        {
            result[pair.Key.ToString()] = ConvertVariantToPlainObject(pair.Value);
        }

        return result;
    }

    private static object? ConvertVariantToPlainObject(Variant variant)
    {
        return variant.VariantType switch
        {
            Variant.Type.Nil => null,
            Variant.Type.Bool => variant.AsBool(),
            Variant.Type.Int => variant.AsInt64(),
            Variant.Type.Float => variant.AsDouble(),
            Variant.Type.String => variant.AsString(),
            _ => variant.ToString(),
        };
    }

    private static Variant ConvertObjectToVariant(object? value)
    {
        return value switch
        {
            null => default,
            string text => Variant.CreateFrom(text),
            bool flag => Variant.CreateFrom(flag),
            int number => Variant.CreateFrom(number),
            long number => Variant.CreateFrom(number),
            float number => Variant.CreateFrom(number),
            double number => Variant.CreateFrom(number),
            _ => Variant.CreateFrom(value.ToString() ?? string.Empty),
        };
    }

    private static string ReadDictString(global::Godot.Collections.Dictionary dict, string key, string fallback = "")
    {
        if (!dict.ContainsKey(key))
        {
            return fallback;
        }

        var v = dict[key];
        if (v.VariantType == Variant.Type.Nil)
        {
            return fallback;
        }

        var text = v.ToString().Trim();
        return string.IsNullOrEmpty(text) ? fallback : text;
    }

    private static int ReadDictInt(global::Godot.Collections.Dictionary dict, string key, int fallback)
    {
        if (!dict.ContainsKey(key))
        {
            return fallback;
        }

        var v = dict[key];
        return v.VariantType switch
        {
            Variant.Type.Int => (int)v.AsInt64(),
            Variant.Type.Float => (int)v.AsDouble(),
            Variant.Type.String => int.TryParse(v.AsString(), out var parsed) ? parsed : fallback,
            _ => fallback,
        };
    }

    private static bool ReadDictBool(global::Godot.Collections.Dictionary dict, string key, bool fallback)
    {
        if (!dict.ContainsKey(key))
        {
            return fallback;
        }

        var v = dict[key];
        return v.VariantType == Variant.Type.Bool ? v.AsBool() : fallback;
    }

    private static int ReadConfigInt(Dictionary<string, object?> config, string key, int fallback)
    {
        if (!config.TryGetValue(key, out var raw) || raw is null)
        {
            return fallback;
        }

        return raw switch
        {
            int n => n,
            long l => (int)l,
            double d => (int)d,
            string s => int.TryParse(s, out var parsed) ? parsed : fallback,
            _ => fallback,
        };
    }

    private static string ReadConfigString(Dictionary<string, object?> config, string key)
    {
        if (!config.TryGetValue(key, out var raw) || raw is null)
        {
            return string.Empty;
        }

        return Convert.ToString(raw)?.Trim() ?? string.Empty;
    }

    private static string NormalizeText(string? value)
    {
        return string.IsNullOrWhiteSpace(value) ? string.Empty : value.Trim();
    }
}
