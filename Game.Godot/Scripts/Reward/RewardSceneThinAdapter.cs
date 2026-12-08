using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using Game.Core.Services.Reward;
using Godot;

namespace Game.Godot.Scripts.Reward;

/// <summary>
/// Thin C# presentation adapter bridging standalone native <c>Game.Godot/Scenes/Reward.tscn</c>
/// controls to governed <see cref="RewardProductionSessionBridge"/> commands and immutable snapshots.
/// </summary>
/// <remarks>
/// Preserves native Reward.tscn manual zones, fails closed on missing or mistyped controls without
/// creating fake nodes, enforces duplicate-submit guards, and unbinds cleanly on <see cref="_ExitTree"/>.
/// </remarks>
[GlobalClass]
public partial class RewardSceneThinAdapter : Node
{
    private const string CardFallbackTexture = "res://Game.Godot/Assets/Textures/Cards/card_reward_defend.png";
    private const string FeedbackSelectDefaultKey = "ui.reward.feedback.select_default";
    private const string FeedbackSelectedKey = "ui.reward.feedback.selected";
    private const string FeedbackSelectFirstKey = "ui.reward.feedback.select_first";
    private const string FeedbackConfirmedKey = "ui.reward.feedback.confirmed";
    private const string FeedbackSkippedKey = "ui.reward.feedback.skipped";
    private const string FeedbackLockedKey = "reward.locked";

    private static readonly string[] LegacyCardNameKeys =
    {
        "ui.reward.card.1.name",
        "ui.reward.card.2.name",
        "ui.reward.card.3.name",
    };

    private Control? _sceneRoot;
    private RewardProductionSessionBridge? _bridge;
    private Node? _mainController;
    private string _contextId = string.Empty;

    private Label? _legacyTitleLabel;
    private Label? _legacyFeedbackLabel;
    private Button? _legacyConfirmButton;
    private Button? _legacySkipButton;
    private readonly PanelContainer?[] _legacyCardSlots = new PanelContainer?[3];
    private readonly TextureButton?[] _legacyArtButtons = new TextureButton?[3];
    private readonly Label?[] _legacyNameLabels = new Label?[3];
    private readonly Label?[] _legacyDescLabels = new Label?[3];

    private Label? _titleLabel;
    private VBoxContainer? _rewardList;
    private Label? _feedbackLabel;
    private Button? _skipAllButton;
    private Control? _cardChoiceOverlay;
    private Label? _cardChoiceTitle;
    private GridContainer? _cardChoiceGrid;
    private Button? _cardChoiceBackButton;
    private Button? _cardChoiceSkipButton;

    private readonly List<(BaseButton Button, Action Handler)> _connectedSignals = new();
    private readonly List<(BaseButton Button, Action Handler)> _dynamicRowSignals = new();
    private readonly List<(BaseButton Button, Action Handler)> _dynamicOverlaySignals = new();
    private readonly Dictionary<string, Dictionary<string, string>> _translationCache = new(StringComparer.Ordinal);

    private string _activeOverlayRewardType = string.Empty;
    private bool _submissionInFlight;
    private bool _lifecycleEnded;

    public bool IsBindingValid { get; private set; }

    public string BindingErrorCode { get; private set; } = string.Empty;

    public bool IsLifecycleEnded => _lifecycleEnded;

    public int SelectedCandidateIndex { get; private set; } = -1;

    public bool IsLocked { get; private set; }

    public string FeedbackText { get; private set; } = string.Empty;

    public override void _ExitTree()
    {
        _lifecycleEnded = true;
        DisconnectAllControls();
        base._ExitTree();
    }

    public bool BindScene(
        Control? sceneRoot,
        RewardProductionSessionBridge? bridge,
        Node? mainController,
        string contextId)
    {
        DisconnectAllControls();
        ResetBindingState();

        if (_lifecycleEnded)
        {
            return FailBinding("adapter_lifecycle_ended", "RewardSceneThinAdapter lifecycle has already ended.");
        }

        if (sceneRoot is null)
        {
            return FailBinding("missing_scene_root", "RewardSceneThinAdapter requires a non-null Reward.tscn root Control.");
        }

        if (bridge is null)
        {
            return FailBinding("missing_bridge", "RewardSceneThinAdapter requires a non-null RewardProductionSessionBridge.");
        }

        var normalizedContext = string.IsNullOrWhiteSpace(contextId) ? string.Empty : contextId.Trim();
        if (string.IsNullOrEmpty(normalizedContext))
        {
            return FailBinding("missing_context_id", "RewardSceneThinAdapter requires a non-empty reward context id.");
        }

        if (!ValidateControl<Label>(sceneRoot, "VBox/Title")
            || !ValidateControl<Label>(sceneRoot, "VBox/Feedback")
            || !ValidateControl<Button>(sceneRoot, "VBox/Actions/ConfirmButton")
            || !ValidateControl<Button>(sceneRoot, "VBox/Actions/SkipButton")
            || !ValidateControl<PanelContainer>(sceneRoot, "VBox/CardList/CardSlot1")
            || !ValidateControl<TextureButton>(sceneRoot, "VBox/CardList/CardSlot1/Body/ArtButton")
            || !ValidateControl<Label>(sceneRoot, "VBox/CardList/CardSlot1/Body/Name")
            || !ValidateControl<Label>(sceneRoot, "VBox/CardList/CardSlot1/Body/Description")
            || !ValidateControl<PanelContainer>(sceneRoot, "VBox/CardList/CardSlot2")
            || !ValidateControl<TextureButton>(sceneRoot, "VBox/CardList/CardSlot2/Body/ArtButton")
            || !ValidateControl<Label>(sceneRoot, "VBox/CardList/CardSlot2/Body/Name")
            || !ValidateControl<Label>(sceneRoot, "VBox/CardList/CardSlot2/Body/Description")
            || !ValidateControl<PanelContainer>(sceneRoot, "VBox/CardList/CardSlot3")
            || !ValidateControl<TextureButton>(sceneRoot, "VBox/CardList/CardSlot3/Body/ArtButton")
            || !ValidateControl<Label>(sceneRoot, "VBox/CardList/CardSlot3/Body/Name")
            || !ValidateControl<Label>(sceneRoot, "VBox/CardList/CardSlot3/Body/Description")
            || !ValidateControl<Label>(sceneRoot, "RootMargin/VBox/Title")
            || !ValidateControl<VBoxContainer>(sceneRoot, "RootMargin/VBox/RewardListScroll/RewardList")
            || !ValidateControl<Label>(sceneRoot, "RootMargin/VBox/Feedback")
            || !ValidateControl<Button>(sceneRoot, "RootMargin/VBox/RewardActions/SkipAllButton")
            || !ValidateControl<Control>(sceneRoot, "CardChoiceOverlay")
            || !ValidateControl<Label>(sceneRoot, "CardChoiceOverlay/Shell/ChoiceVBox/ChoiceTitle")
            || !ValidateControl<GridContainer>(sceneRoot, "CardChoiceOverlay/Shell/ChoiceVBox/ChoiceScroll/ChoiceGrid")
            || !ValidateControl<Button>(sceneRoot, "CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/BackButton")
            || !ValidateControl<Button>(sceneRoot, "CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/SkipButton"))
        {
            return false;
        }

        _sceneRoot = sceneRoot;
        _bridge = bridge;
        _mainController = mainController;
        _contextId = normalizedContext;

        _legacyTitleLabel = sceneRoot.GetNodeOrNull<Label>("VBox/Title");
        _legacyFeedbackLabel = sceneRoot.GetNodeOrNull<Label>("VBox/Feedback");
        _legacyConfirmButton = sceneRoot.GetNodeOrNull<Button>("VBox/Actions/ConfirmButton");
        _legacySkipButton = sceneRoot.GetNodeOrNull<Button>("VBox/Actions/SkipButton");

        _legacyCardSlots[0] = sceneRoot.GetNodeOrNull<PanelContainer>("VBox/CardList/CardSlot1");
        _legacyArtButtons[0] = sceneRoot.GetNodeOrNull<TextureButton>("VBox/CardList/CardSlot1/Body/ArtButton");
        _legacyNameLabels[0] = sceneRoot.GetNodeOrNull<Label>("VBox/CardList/CardSlot1/Body/Name");
        _legacyDescLabels[0] = sceneRoot.GetNodeOrNull<Label>("VBox/CardList/CardSlot1/Body/Description");

        _legacyCardSlots[1] = sceneRoot.GetNodeOrNull<PanelContainer>("VBox/CardList/CardSlot2");
        _legacyArtButtons[1] = sceneRoot.GetNodeOrNull<TextureButton>("VBox/CardList/CardSlot2/Body/ArtButton");
        _legacyNameLabels[1] = sceneRoot.GetNodeOrNull<Label>("VBox/CardList/CardSlot2/Body/Name");
        _legacyDescLabels[1] = sceneRoot.GetNodeOrNull<Label>("VBox/CardList/CardSlot2/Body/Description");

        _legacyCardSlots[2] = sceneRoot.GetNodeOrNull<PanelContainer>("VBox/CardList/CardSlot3");
        _legacyArtButtons[2] = sceneRoot.GetNodeOrNull<TextureButton>("VBox/CardList/CardSlot3/Body/ArtButton");
        _legacyNameLabels[2] = sceneRoot.GetNodeOrNull<Label>("VBox/CardList/CardSlot3/Body/Name");
        _legacyDescLabels[2] = sceneRoot.GetNodeOrNull<Label>("VBox/CardList/CardSlot3/Body/Description");

        _titleLabel = sceneRoot.GetNodeOrNull<Label>("RootMargin/VBox/Title");
        _rewardList = sceneRoot.GetNodeOrNull<VBoxContainer>("RootMargin/VBox/RewardListScroll/RewardList");
        _feedbackLabel = sceneRoot.GetNodeOrNull<Label>("RootMargin/VBox/Feedback");
        _skipAllButton = sceneRoot.GetNodeOrNull<Button>("RootMargin/VBox/RewardActions/SkipAllButton");
        _cardChoiceOverlay = sceneRoot.GetNodeOrNull<Control>("CardChoiceOverlay");
        _cardChoiceTitle = sceneRoot.GetNodeOrNull<Label>("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceTitle");
        _cardChoiceGrid = sceneRoot.GetNodeOrNull<GridContainer>("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceScroll/ChoiceGrid");
        _cardChoiceBackButton = sceneRoot.GetNodeOrNull<Button>("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/BackButton");
        _cardChoiceSkipButton = sceneRoot.GetNodeOrNull<Button>("CardChoiceOverlay/Shell/ChoiceVBox/ChoiceActions/SkipButton");

        ConnectButton(_legacyConfirmButton!, () => _ = OnConfirmPressed());
        ConnectButton(_legacySkipButton!, () => _ = OnSkipPressed());
        ConnectButton(_skipAllButton!, () => _ = OnSkipAllPressed());
        ConnectButton(_cardChoiceBackButton!, () => _ = OnRouteReturnRequested());
        ConnectButton(_cardChoiceSkipButton!, () => _ = OnOverlaySkipPressed());

        for (var i = 0; i < _legacyArtButtons.Length; i++)
        {
            var capturedIndex = i;
            ConnectButton(_legacyArtButtons[i]!, () => _ = OnSelectCandidate(capturedIndex));
        }

        IsBindingValid = true;
        BindingErrorCode = string.Empty;
        RefreshViewFromImmutableSnapshot();
        return true;
    }

    public global::Godot.Collections.Dictionary GetImmutableSnapshotForView()
    {
        if (!IsBindingValid || _bridge is null || string.IsNullOrEmpty(_contextId))
        {
            return new global::Godot.Collections.Dictionary();
        }

        return _bridge.GetImmutableSceneSnapshot(_contextId);
    }

    public global::Godot.Collections.Dictionary OnSelectCandidate(int candidateIndex)
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        var result = _bridge!.PreviewSelection(_contextId, candidateIndex);
        if (!ReadBool(result, "ok"))
        {
            FeedbackText = ResolveText(FeedbackSelectFirstKey, "Select a reward first.");
            RefreshViewFromImmutableSnapshot();
            return result;
        }

        SelectedCandidateIndex = candidateIndex;
        var selectedName = ReadString(result, "selected_card_name");
        FeedbackText = candidateIndex >= 0
            ? ResolveText(FeedbackSelectedKey, "Selected reward {0}").Replace("{0}", selectedName)
            : ResolveText(FeedbackSelectDefaultKey, "Select a reward.");
        RefreshViewFromImmutableSnapshot();
        return result;
    }

    public global::Godot.Collections.Dictionary OnConfirmPressed()
    {
        return ConfirmSelectedCard(legacyAutoSkipRemainingEntries: false);
    }

    public global::Godot.Collections.Dictionary ConfirmSelectedCard(bool legacyAutoSkipRemainingEntries)
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        if (_submissionInFlight)
        {
            return BlockedResult("submission_in_flight", "A reward submission is already in progress.");
        }

        _submissionInFlight = true;
        try
        {
            var snapshot = _bridge!.GetImmutableSceneSnapshot(_contextId);
            var primaryEntry = FindFirstCardChoiceEntry(snapshot);
            var rewardType = primaryEntry is not null ? ReadString(primaryEntry, "reward_type") : string.Empty;

            var outcome = _bridge.ConfirmCardEntry(
                _contextId,
                rewardType,
                SelectedCandidateIndex,
                legacyAutoSkipRemainingEntries);
            if (!ReadBool(outcome, "ok"))
            {
                var errCode = ReadString(outcome, "error_code");
                FeedbackText = string.Equals(errCode, RewardCommandErrorCodes.AlreadySettled, StringComparison.Ordinal)
                    ? ResolveText(FeedbackLockedKey, "Reward is locked.")
                    : ResolveText(FeedbackSelectFirstKey, "Select a reward first.");
                RefreshViewFromImmutableSnapshot();
                return outcome;
            }

            ApplyGovernedOutcomeAndRefresh(outcome, ResolveText(FeedbackConfirmedKey, "Reward confirmed."));
            return outcome;
        }
        finally
        {
            _submissionInFlight = false;
        }
    }

    public global::Godot.Collections.Dictionary OnSkipPressed()
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        if (_submissionInFlight)
        {
            return BlockedResult("submission_in_flight", "A reward submission is already in progress.");
        }

        _submissionInFlight = true;
        try
        {
            var snapshot = _bridge!.GetImmutableSceneSnapshot(_contextId);
            var primaryEntry = FindFirstCardChoiceEntry(snapshot);
            if (primaryEntry is null)
            {
                FeedbackText = ResolveText(FeedbackSelectFirstKey, "Select a reward first.");
                RefreshViewFromImmutableSnapshot();
                return BlockedResult(RewardCommandErrorCodes.AlreadySettled, "No active card choice to skip.");
            }

            var rewardType = ReadString(primaryEntry, "reward_type");
            var outcome = _bridge.SkipRewardEntry(_contextId, rewardType, SelectedCandidateIndex);
            if (!ReadBool(outcome, "ok"))
            {
                FeedbackText = ResolveText(FeedbackLockedKey, "Reward is locked.");
                RefreshViewFromImmutableSnapshot();
                return outcome;
            }

            ApplyGovernedOutcomeAndRefresh(outcome, ResolveText(FeedbackSkippedKey, "Reward skipped."));
            return outcome;
        }
        finally
        {
            _submissionInFlight = false;
        }
    }

    public global::Godot.Collections.Dictionary OnRouteReturnRequested()
    {
        var guard = CheckCommandPreconditions(allowWhenLocked: true);
        if (guard is not null)
        {
            return guard;
        }

        if (!IsLocked && _cardChoiceOverlay is not null && _cardChoiceOverlay.Visible)
        {
            var previewResult = _bridge!.RequestRouteReturn(_contextId, uncommittedPreview: true);
            CloseCardChoiceOverlay();
            RefreshViewFromImmutableSnapshot();
            return previewResult;
        }

        var result = _bridge!.RequestRouteReturn(_contextId, uncommittedPreview: false);
        if (!ReadBool(result, "ok"))
        {
            FeedbackText = ResolveText(FeedbackSelectFirstKey, "Select a reward first.");
            RefreshViewFromImmutableSnapshot();
            return result;
        }

        if (ReadBool(result, "transition_committed"))
        {
            ApplyGovernedOutcomeAndRefresh(result, FeedbackText);
        }
        else
        {
            CloseCardChoiceOverlay();
            RefreshViewFromImmutableSnapshot();
        }

        return result;
    }

    public global::Godot.Collections.Dictionary OnRewardEntryActivated(string rewardType)
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        var normalizedType = string.IsNullOrWhiteSpace(rewardType) ? string.Empty : rewardType.Trim();
        if (normalizedType.EndsWith("_card_choice", StringComparison.Ordinal))
        {
            var snapshot = _bridge!.GetImmutableSceneSnapshot(_contextId);
            var entry = FindEntryByRewardType(snapshot, normalizedType);
            if (entry is null)
            {
                return BlockedResult(RewardCommandErrorCodes.AlreadySettled, "Card choice entry is already resolved.");
            }

            OpenCardChoiceOverlay(entry);
            return new global::Godot.Collections.Dictionary
            {
                { "ok", true },
                { "action", "open_overlay" },
                { "reward_type", normalizedType },
                { "writeback_committed", false },
                { "route_transition_committed", false },
            };
        }

        if (_submissionInFlight)
        {
            return BlockedResult("submission_in_flight", "A reward submission is already in progress.");
        }

        _submissionInFlight = true;
        try
        {
            var outcome = _bridge!.ClaimNonCardEntry(_contextId, normalizedType);
            if (!ReadBool(outcome, "ok"))
            {
                FeedbackText = ResolveText(FeedbackLockedKey, "Reward is locked.");
                RefreshViewFromImmutableSnapshot();
                return outcome;
            }

            ApplyGovernedOutcomeAndRefresh(outcome, ResolveText(FeedbackConfirmedKey, "Reward confirmed."));
            return outcome;
        }
        finally
        {
            _submissionInFlight = false;
        }
    }

    public global::Godot.Collections.Dictionary OnOverlayCandidateChosen(string rewardType, int candidateIndex)
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        if (_submissionInFlight)
        {
            return BlockedResult("submission_in_flight", "A reward submission is already in progress.");
        }

        _submissionInFlight = true;
        try
        {
            var outcome = _bridge!.ConfirmCardEntry(
                _contextId,
                rewardType,
                candidateIndex,
                legacyAutoSkipRemainingEntries: false);
            if (!ReadBool(outcome, "ok"))
            {
                var errCode = ReadString(outcome, "error_code");
                FeedbackText = string.Equals(errCode, RewardCommandErrorCodes.AlreadySettled, StringComparison.Ordinal)
                    ? ResolveText(FeedbackLockedKey, "Reward is locked.")
                    : ResolveText(FeedbackSelectFirstKey, "Select a reward first.");
                RefreshViewFromImmutableSnapshot();
                return outcome;
            }

            ApplyGovernedOutcomeAndRefresh(outcome, ResolveText(FeedbackConfirmedKey, "Reward confirmed."));
            return outcome;
        }
        finally
        {
            _submissionInFlight = false;
        }
    }

    public global::Godot.Collections.Dictionary OnOverlaySkipPressed()
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        if (_cardChoiceOverlay is null || !_cardChoiceOverlay.Visible || string.IsNullOrEmpty(_activeOverlayRewardType))
        {
            return BlockedResult("overlay_not_open", "Card choice overlay is not active.");
        }

        if (_submissionInFlight)
        {
            return BlockedResult("submission_in_flight", "A reward submission is already in progress.");
        }

        _submissionInFlight = true;
        try
        {
            var outcome = _bridge!.SkipRewardEntry(_contextId, _activeOverlayRewardType, SelectedCandidateIndex);
            if (!ReadBool(outcome, "ok"))
            {
                FeedbackText = ResolveText(FeedbackLockedKey, "Reward is locked.");
                RefreshViewFromImmutableSnapshot();
                return outcome;
            }

            ApplyGovernedOutcomeAndRefresh(outcome, ResolveText(FeedbackSkippedKey, "Reward skipped."));
            return outcome;
        }
        finally
        {
            _submissionInFlight = false;
        }
    }

    public global::Godot.Collections.Dictionary OnSkipAllPressed()
    {
        var guard = CheckCommandPreconditions();
        if (guard is not null)
        {
            return guard;
        }

        if (_submissionInFlight)
        {
            return BlockedResult("submission_in_flight", "A reward submission is already in progress.");
        }

        _submissionInFlight = true;
        try
        {
            var outcome = _bridge!.SkipAllRemainingEntries(_contextId, SelectedCandidateIndex);
            if (!ReadBool(outcome, "ok"))
            {
                FeedbackText = ResolveText(FeedbackLockedKey, "Reward is locked.");
                RefreshViewFromImmutableSnapshot();
                return outcome;
            }

            ApplyGovernedOutcomeAndRefresh(outcome, ResolveText(FeedbackSkippedKey, "Reward skipped."));
            return outcome;
        }
        finally
        {
            _submissionInFlight = false;
        }
    }

    public void ShowLockedFeedback()
    {
        IsLocked = true;
        FeedbackText = ResolveText(FeedbackLockedKey, "Reward is locked.");
        RefreshViewFromImmutableSnapshot();
    }

    public void SetLocaleAndRefresh(string locale)
    {
        if (!string.IsNullOrWhiteSpace(locale))
        {
            TranslationServer.SetLocale(locale.Trim());
        }

        FeedbackText = ResolveText(FeedbackSelectDefaultKey, "Select a reward.");
        RefreshViewFromImmutableSnapshot();
    }

    public void RefreshLocaleOnly()
    {
        FeedbackText = ResolveText(FeedbackSelectDefaultKey, "Select a reward.");
        RefreshViewFromImmutableSnapshot();
    }

    public void RefreshViewFromImmutableSnapshot()
    {
        if (!IsBindingValid || _bridge is null || _lifecycleEnded)
        {
            return;
        }

        var snapshot = _bridge.GetImmutableSceneSnapshot(_contextId);
        var isSettled = ReadBool(snapshot, "is_settled");
        if (isSettled)
        {
            IsLocked = true;
        }

        if (string.IsNullOrEmpty(FeedbackText))
        {
            FeedbackText = isSettled
                ? ResolveText(FeedbackLockedKey, "Reward is locked.")
                : ResolveText(FeedbackSelectDefaultKey, "Select a reward.");
        }

        var entries = ReadDictionaryArray(snapshot, "entries");
        var visibleCards = GetVisibleCardsFromSnapshot(snapshot);

        _legacyTitleLabel!.Text = ResolveText("ui.reward.title", "Reward");
        _titleLabel!.Text = ResolveText("ui.reward.title", "Reward");
        _feedbackLabel!.Text = FeedbackText;
        _legacyFeedbackLabel!.Text = FeedbackText;
        _legacyConfirmButton!.Text = ResolveText("ui.reward.confirm", "Confirm");
        _legacySkipButton!.Text = ResolveText("ui.reward.skip", "Skip");
        _skipAllButton!.Text = ResolveText("ui.reward.skip_all", "Skip Remaining Rewards");
        _cardChoiceBackButton!.Text = ResolveText("ui.menu.cancel", "Back");
        _cardChoiceSkipButton!.Text = ResolveText("ui.reward.skip", "Pass Reward");

        var hasCards = visibleCards.Count > 0;
        _skipAllButton.Disabled = IsLocked || entries.Count == 0;
        _legacyConfirmButton.Disabled = IsLocked || !hasCards;
        _legacySkipButton.Disabled = IsLocked || !hasCards;

        RebuildRewardList(entries);
        RenderLegacyCardSlots(visibleCards);
    }

    public string GetOfferSourceForView()
    {
        var snapshot = GetImmutableSnapshotForView();
        return ReadString(snapshot, "source");
    }

    public global::Godot.Collections.Array<string> GetOfferedCardIdsForView()
    {
        var ids = new global::Godot.Collections.Array<string>();
        var snapshot = GetImmutableSnapshotForView();
        foreach (var card in GetVisibleCardsFromSnapshot(snapshot))
        {
            var id = ReadString(card, "id");
            if (!string.IsNullOrEmpty(id))
            {
                ids.Add(id);
            }
        }

        return ids;
    }

    public global::Godot.Collections.Array<global::Godot.Collections.Dictionary> GetVisibleRewardEntriesForView()
    {
        var result = new global::Godot.Collections.Array<global::Godot.Collections.Dictionary>();
        var snapshot = GetImmutableSnapshotForView();
        foreach (var entry in ReadDictionaryArray(snapshot, "entries"))
        {
            result.Add(entry.Duplicate(true));
        }

        return result;
    }

    public int GetVisibleCardSlotCountForView()
    {
        var count = 0;
        foreach (var slot in _legacyCardSlots)
        {
            if (slot is not null && slot.Visible)
            {
                count++;
            }
        }

        return count;
    }

    public bool CanConfirmSelected(int index)
    {
        return !IsLocked
            && SelectedCandidateIndex == index
            && index >= 0
            && index < GetOfferedCardIdsForView().Count;
    }

    private void ApplyGovernedOutcomeAndRefresh(global::Godot.Collections.Dictionary outcome, string feedback)
    {
        if (_mainController is not null && _mainController.HasMethod("ApplyGovernedRewardOutcome"))
        {
            _mainController.Call("ApplyGovernedRewardOutcome", outcome);
        }

        var scenePath = ReadString(outcome, "scene_path");
        var stillOnReward = string.Equals(scenePath, RewardProductionSessionBridge.RewardScenePath, StringComparison.Ordinal);
        IsLocked = !stillOnReward || ReadBool(outcome, "route_transition_committed");
        FeedbackText = feedback;
        CloseCardChoiceOverlay();
        SelectedCandidateIndex = -1;
        RefreshViewFromImmutableSnapshot();
    }

    private void RebuildRewardList(List<global::Godot.Collections.Dictionary> entries)
    {
        DisconnectSignalList(_dynamicRowSignals);
        foreach (var child in _rewardList!.GetChildren())
        {
            _rewardList.RemoveChild(child);
            child.QueueFree();
        }

        foreach (var entry in entries)
        {
            var row = BuildRewardRow(entry);
            _rewardList.AddChild(row);
        }
    }

    private Control BuildRewardRow(global::Godot.Collections.Dictionary entry)
    {
        var rewardType = ReadString(entry, "reward_type");
        var row = new HBoxContainer
        {
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            CustomMinimumSize = new Vector2(0, 88),
        };

        var icon = new TextureRect
        {
            CustomMinimumSize = new Vector2(72, 72),
            ExpandMode = TextureRect.ExpandModeEnum.FitWidthProportional,
            StretchMode = TextureRect.StretchModeEnum.KeepAspectCentered,
            Texture = LoadTextureFromFile(ReadString(entry, "icon_path", CardFallbackTexture)),
        };
        row.AddChild(icon);

        var title = ReadString(entry, "title");
        var tooltip = ReadString(entry, "tooltip");
        var nameButton = new Button
        {
            Alignment = HorizontalAlignment.Left,
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            Text = title,
            TooltipText = tooltip,
            Disabled = IsLocked,
        };
        Action rowHandler = () => _ = OnRewardEntryActivated(rewardType);
        nameButton.Pressed += rowHandler;
        _dynamicRowSignals.Add((nameButton, rowHandler));
        row.AddChild(nameButton);

        var tip = new Label
        {
            SizeFlagsHorizontal = Control.SizeFlags.ExpandFill,
            AutowrapMode = TextServer.AutowrapMode.WordSmart,
            Text = tooltip,
        };
        row.AddChild(tip);

        return row;
    }

    private void OpenCardChoiceOverlay(global::Godot.Collections.Dictionary entry)
    {
        var rewardType = ReadString(entry, "reward_type");
        _activeOverlayRewardType = rewardType;
        _cardChoiceOverlay!.Visible = true;
        _cardChoiceTitle!.Text = ReadString(entry, "title", "Choose Reward");

        DisconnectSignalList(_dynamicOverlaySignals);
        foreach (var child in _cardChoiceGrid!.GetChildren())
        {
            _cardChoiceGrid.RemoveChild(child);
            child.QueueFree();
        }

        var cards = ReadDictionaryArray(entry, "cards");
        for (var i = 0; i < cards.Count; i++)
        {
            var card = cards[i];
            var capturedIndex = i;
            var displayName = ReadString(card, "display_name", ReadString(card, "name"));
            var displayDesc = ReadString(card, "display_description", ReadString(card, "description"));
            var labelText = $"{displayName}\n{displayDesc}";
            var button = new Button
            {
                CustomMinimumSize = new Vector2(260, 360),
                Text = labelText,
                TooltipText = labelText,
                Disabled = IsLocked,
            };
            Action candidateHandler = () => _ = OnOverlayCandidateChosen(rewardType, capturedIndex);
            button.Pressed += candidateHandler;
            _dynamicOverlaySignals.Add((button, candidateHandler));
            _cardChoiceGrid.AddChild(button);
        }
    }

    private void CloseCardChoiceOverlay()
    {
        DisconnectSignalList(_dynamicOverlaySignals);
        if (_cardChoiceOverlay is not null)
        {
            _cardChoiceOverlay.Visible = false;
        }

        _activeOverlayRewardType = string.Empty;
    }

    private void RenderLegacyCardSlots(List<global::Godot.Collections.Dictionary> visibleCards)
    {
        for (var i = 0; i < _legacyCardSlots.Length; i++)
        {
            var slot = _legacyCardSlots[i]!;
            var visible = i < visibleCards.Count;
            slot.Visible = visible;
            _legacyArtButtons[i]!.Disabled = IsLocked || !visible;
            if (!visible)
            {
                continue;
            }

            var card = visibleCards[i];
            var fallbackName = ResolveText(LegacyCardNameKeys[i], $"Reward Card {i + 1}");
            _legacyNameLabels[i]!.Text = ReadString(card, "display_name", ReadString(card, "name", fallbackName));
            _legacyDescLabels[i]!.Text = ReadString(card, "display_description", ReadString(card, "description"));

            var texture = LoadTextureFromFile(ReadString(card, "art_path", CardFallbackTexture));
            _legacyArtButtons[i]!.TextureNormal = texture;
            _legacyArtButtons[i]!.TexturePressed = texture;
            _legacyArtButtons[i]!.TextureHover = texture;
        }
    }

    private global::Godot.Collections.Dictionary? CheckCommandPreconditions(bool allowWhenLocked = false)
    {
        if (_lifecycleEnded)
        {
            return BlockedResult("adapter_lifecycle_ended", "RewardSceneThinAdapter has exited the scene tree.");
        }

        if (!IsBindingValid || _bridge is null)
        {
            var code = string.IsNullOrEmpty(BindingErrorCode) ? "adapter_not_bound" : BindingErrorCode;
            return BlockedResult(code, "RewardSceneThinAdapter is not validly bound to native Reward.tscn controls.");
        }

        if (!allowWhenLocked && IsLocked)
        {
            return BlockedResult(RewardCommandErrorCodes.AlreadySettled, "Reward scene is already settled and locked.");
        }

        return null;
    }

    private bool ValidateControl<T>(Control sceneRoot, string nodePath) where T : Node
    {
        var raw = sceneRoot.GetNodeOrNull(nodePath);
        if (raw is null)
        {
            return FailBinding(
                $"missing_control:{nodePath}",
                $"Reward.tscn is missing required control at '{nodePath}'.");
        }

        if (raw is not T)
        {
            return FailBinding(
                $"control_type_mismatch:{nodePath}",
                $"Reward.tscn node '{nodePath}' has type '{raw.GetType().Name}', expected '{typeof(T).Name}'.");
        }

        return true;
    }

    private bool FailBinding(string errorCode, string message)
    {
        IsBindingValid = false;
        BindingErrorCode = errorCode;
        GD.PushError($"[RewardSceneThinAdapter] {errorCode}: {message}");
        return false;
    }

    private void ResetBindingState()
    {
        IsBindingValid = false;
        BindingErrorCode = string.Empty;
        _sceneRoot = null;
        _bridge = null;
        _mainController = null;
        _contextId = string.Empty;
        _activeOverlayRewardType = string.Empty;
        SelectedCandidateIndex = -1;
        IsLocked = false;
        _submissionInFlight = false;
        FeedbackText = string.Empty;
    }

    private void ConnectButton(BaseButton button, Action handler)
    {
        button.Pressed += handler;
        _connectedSignals.Add((button, handler));
    }

    private void DisconnectAllControls()
    {
        DisconnectSignalList(_connectedSignals);
        DisconnectSignalList(_dynamicRowSignals);
        DisconnectSignalList(_dynamicOverlaySignals);
    }

    private static void DisconnectSignalList(List<(BaseButton Button, Action Handler)> signals)
    {
        foreach (var (button, handler) in signals)
        {
            if (GodotObject.IsInstanceValid(button))
            {
                button.Pressed -= handler;
            }
        }

        signals.Clear();
    }

    private string ResolveText(string key, string fallback = "")
    {
        var translated = TranslationServer.Translate(key).ToString().Trim();
        if (!string.IsNullOrEmpty(translated) && !string.Equals(translated, key, StringComparison.Ordinal))
        {
            return translated;
        }

        var locale = (TranslationServer.GetLocale() ?? string.Empty).Trim().ToLowerInvariant();
        var csvPath = locale.StartsWith("zh", StringComparison.Ordinal)
            ? "res://Game.Godot/Translations/zh-CN.csv"
            : "res://Game.Godot/Translations/en.csv";
        var values = LoadTranslationValues(csvPath);
        if (values.TryGetValue(key, out var found) && !string.IsNullOrEmpty(found))
        {
            return found;
        }

        return string.IsNullOrEmpty(fallback) ? key : fallback;
    }

    private Dictionary<string, string> LoadTranslationValues(string resPath)
    {
        if (_translationCache.TryGetValue(resPath, out var cached))
        {
            return cached;
        }

        var map = new Dictionary<string, string>(StringComparer.Ordinal);
        var absolutePath = ProjectSettings.GlobalizePath(resPath);
        if (!File.Exists(absolutePath))
        {
            var altPath = ProjectSettings.GlobalizePath(resPath.Replace("res://Game.Godot/", "res://../Game.Godot/"));
            if (File.Exists(altPath))
            {
                absolutePath = altPath;
            }
        }

        if (File.Exists(absolutePath))
        {
            var raw = File.ReadAllText(absolutePath, Encoding.UTF8);
            foreach (var line in raw.Split('\n'))
            {
                var trimmed = line.Trim();
                if (string.IsNullOrEmpty(trimmed) || trimmed.StartsWith("key,value", StringComparison.Ordinal))
                {
                    continue;
                }

                var comma = trimmed.IndexOf(',');
                if (comma <= 0)
                {
                    continue;
                }

                var entryKey = trimmed[..comma].Trim();
                var entryValue = trimmed[(comma + 1)..].Trim();
                if (!string.IsNullOrEmpty(entryKey) && !string.IsNullOrEmpty(entryValue))
                {
                    map[entryKey] = entryValue;
                }
            }
        }

        _translationCache[resPath] = map;
        return map;
    }

    private static Texture2D? LoadTextureFromFile(string resourcePath)
    {
        if (string.IsNullOrWhiteSpace(resourcePath))
        {
            return null;
        }

        var absolutePath = ProjectSettings.GlobalizePath(resourcePath.Trim());
        if (!File.Exists(absolutePath))
        {
            return null;
        }

        var image = new Image();
        if (image.Load(absolutePath) != Error.Ok)
        {
            return null;
        }

        return ImageTexture.CreateFromImage(image);
    }

    private static global::Godot.Collections.Dictionary BlockedResult(string errorCode, string message)
    {
        return new global::Godot.Collections.Dictionary
        {
            { "ok", false },
            { "error_code", errorCode },
            { "error_message", message },
            { "writeback_committed", false },
            { "route_transition_committed", false },
        };
    }

    private static global::Godot.Collections.Dictionary? FindFirstCardChoiceEntry(
        global::Godot.Collections.Dictionary snapshot)
    {
        global::Godot.Collections.Dictionary? fallback = null;
        foreach (var entry in ReadDictionaryArray(snapshot, "entries"))
        {
            var rewardType = ReadString(entry, "reward_type");
            if (!rewardType.EndsWith("_card_choice", StringComparison.Ordinal))
            {
                continue;
            }

            var cards = ReadDictionaryArray(entry, "cards");
            if (cards.Count >= 3)
            {
                return entry;
            }

            fallback ??= entry;
        }

        return fallback;
    }

    private static global::Godot.Collections.Dictionary? FindEntryByRewardType(
        global::Godot.Collections.Dictionary snapshot,
        string rewardType)
    {
        foreach (var entry in ReadDictionaryArray(snapshot, "entries"))
        {
            if (string.Equals(ReadString(entry, "reward_type"), rewardType, StringComparison.Ordinal))
            {
                return entry;
            }
        }

        return null;
    }

    private static List<global::Godot.Collections.Dictionary> GetVisibleCardsFromSnapshot(
        global::Godot.Collections.Dictionary snapshot)
    {
        var firstCardEntry = FindFirstCardChoiceEntry(snapshot);
        if (firstCardEntry is null)
        {
            return new List<global::Godot.Collections.Dictionary>();
        }

        return ReadDictionaryArray(firstCardEntry, "cards");
    }

    private static List<global::Godot.Collections.Dictionary> ReadDictionaryArray(
        global::Godot.Collections.Dictionary source,
        string key)
    {
        var list = new List<global::Godot.Collections.Dictionary>();
        if (!source.ContainsKey(key))
        {
            return list;
        }

        var variant = source[key];
        if (variant.VariantType != Variant.Type.Array)
        {
            return list;
        }

        foreach (var item in variant.AsGodotArray())
        {
            if (item.VariantType == Variant.Type.Dictionary)
            {
                list.Add(item.AsGodotDictionary());
            }
        }

        return list;
    }

    private static string ReadString(
        global::Godot.Collections.Dictionary dict,
        string key,
        string fallback = "")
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

    private static bool ReadBool(global::Godot.Collections.Dictionary dict, string key)
    {
        return dict.ContainsKey(key)
            && dict[key].VariantType == Variant.Type.Bool
            && dict[key].AsBool();
    }
}
