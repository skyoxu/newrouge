using System;
using Godot;

namespace Game.Godot.Scripts.Navigation;

public partial class ScreenNavigator : Node
{
    [Export] public NodePath ScreenRootPath { get; set; } = new NodePath("../ScreenRoot");
    [Export] public NodePath OverlaysPath { get; set; } = new NodePath("../Overlays");
    [Export] public bool UseFadeTransition { get; set; } = true;
    [Export] public float FadeDurationSec { get; set; } = 0.25f;

    private Control? _root;
    private Control? _overlays;
    private Node? _current;
    private Node? _cachedMap;
    private bool _busy;
    private readonly global::Godot.Collections.Array<string> _routeHistory = new();
    private string _currentScenePath = string.Empty;

    public override void _Ready()
    {
        _root = GetNodeOrNull<Control>(ScreenRootPath);
        if (_root == null)
        {
            GD.PushWarning("[Navigator] ScreenRoot not found; navigation disabled.");
        }
        _overlays = GetNodeOrNull<Control>(OverlaysPath);
    }

    public bool SwitchTo(string scenePath)
    {
        if (_busy) return false;
        if (_root == null) return false;
        var packed = ResourceLoader.Load<PackedScene>(scenePath);
        if (packed == null)
        {
            GD.PushWarning($"[Navigator] Scene not found: {scenePath}");
            return false;
        }
        if (UseFadeTransition && _overlays != null)
        {
            _ = FadeAndSwitch(packed, scenePath);
            return true;
        }
        DoSwitch(packed, scenePath);
        return true;
    }

    public global::Godot.Collections.Array<string> GetRouteHistoryForTest()
    {
        return new global::Godot.Collections.Array<string>(_routeHistory);
    }

    public string CurrentScenePath => _currentScenePath;

    public string GetCurrentScenePath()
    {
        return _currentScenePath;
    }

    public string GetCurrentScenePathForTest()
    {
        return GetCurrentScenePath();
    }

    public void ClearRouteHistoryForTest()
    {
        _routeHistory.Clear();
    }

    public bool ClearCurrentSceneForTest()
    {
        if (_current != null)
        {
            if (_current.HasMethod("Exit"))
            {
                _current.CallDeferred("Exit");
            }

            _current.QueueFree();
            _current = null;
        }

        if (_cachedMap != null)
        {
            _cachedMap.QueueFree();
            _cachedMap = null;
        }

        _currentScenePath = string.Empty;
        return true;
    }

    private void DoSwitch(PackedScene packed, string scenePath)
    {
        // Call Exit on current if present, then remove
        if (_current != null && _current.HasMethod("Exit"))
        {
            _current.CallDeferred("Exit");
        }
        if (_current != null && _currentScenePath.EndsWith("/Map.tscn", StringComparison.Ordinal))
        {
            _cachedMap = _current;
        }
        foreach (var child in _root.GetChildren())
        {
            if (child == _cachedMap)
            {
                if (child is CanvasItem cachedCanvas)
                {
                    cachedCanvas.Visible = false;
                }
                continue;
            }
            child.QueueFree();
        }
        _current = null;
        var inst = scenePath.EndsWith("/Map.tscn", StringComparison.Ordinal)
            && _cachedMap is not null
            && GodotObject.IsInstanceValid(_cachedMap)
            ? _cachedMap
            : packed.Instantiate();
        if (inst.GetParent() != _root)
        {
            _root!.AddChild(inst);
        }
        if (inst is CanvasItem canvas)
        {
            canvas.Visible = true;
        }
        _current = inst;
        _currentScenePath = scenePath;
        _routeHistory.Add(scenePath);
        if (_current.HasMethod("Enter")) _current.CallDeferred("Enter");
    }

    private async System.Threading.Tasks.Task FadeAndSwitch(PackedScene packed, string scenePath)
    {
        if (_overlays == null)
        {
            DoSwitch(packed, scenePath);
            return;
        }
        _busy = true;
        var fade = new ColorRect
        {
            Name = "__ScreenFade__",
            Color = new Color(0, 0, 0, 0),
            MouseFilter = Control.MouseFilterEnum.Stop // block input during transition
        };
        fade.SetAnchorsPreset(Control.LayoutPreset.FullRect);
        _overlays.AddChild(fade);
        var tween = _overlays.CreateTween();
        tween.TweenProperty(fade, "color:a", 1.0, FadeDurationSec).SetTrans(Tween.TransitionType.Cubic).SetEase(Tween.EaseType.In);
        await ToSignal(tween, Tween.SignalName.Finished);

        // Switch content while fully faded
        DoSwitch(packed, scenePath);

        var tween2 = _overlays.CreateTween();
        tween2.TweenProperty(fade, "color:a", 0.0, FadeDurationSec).SetTrans(Tween.TransitionType.Cubic).SetEase(Tween.EaseType.Out);
        await ToSignal(tween2, Tween.SignalName.Finished);
        fade.QueueFree();
        _busy = false;
    }
}
