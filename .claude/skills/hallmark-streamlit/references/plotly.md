# Plotly, the Hallmark way

`hallmark/references/data-viz.md` translated to Plotly in Streamlit. Read that file for the reasons; this one is the settings.

## One theme function

All chart chrome comes from one function in the style module, built from the same token dict as the CSS:

```python
def chart_theme(fig):
    fig.update_layout(
        font=dict(family=BODY_STACK, color=T['ink-2'], size=13),
        title=dict(x=0, xanchor='left', font=dict(family=DISPLAY_STACK, color=T['ink'], size=16)),
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
        margin=dict(l=8, r=8, t=56, b=8),
        hoverlabel=dict(bgcolor=T['paper'], bordercolor=T['rule'], font=dict(family=BODY_STACK, color=T['ink'])),
        legend=dict(orientation='h', y=1.02, x=0, xanchor='left', title_text=''),
        colorway=SERIES,
    )
    fig.update_xaxes(gridcolor=T['rule'], linecolor=T['rule'], zeroline=False, ticks='', tickfont=dict(color=T['muted']))
    fig.update_yaxes(gridcolor=T['rule'], linecolor=T['rule'], zeroline=False, ticks='', tickfont=dict(color=T['muted']),
                     separatethousands=True, nticks=5)
    return fig
```

`st.plotly_chart(fig, theme=None, config={'displaylogo': False})` when the figure is fully themed, so Streamlit's own template does not fight it.

## Form first

| The data is | Plotly form |
| --- | --- |
| one value | `st.metric`, never a one-bar chart or a gauge (`go.Indicator` is out) |
| 2 to 5 values compared | horizontal `go.Bar` (`orientation='h'`), sorted |
| a series over time | `go.Scatter(mode='lines')` |
| more than about 7 categories | `st.dataframe` with `column_config.ProgressColumn` or a sorted bar of the top N plus "Other" in muted |
| parts of a whole | a single stacked horizontal bar; never `go.Pie` or a donut |
| places | `scatter_map`/`density_map` on a muted base style (`carto-positron`), one sequential ramp from `chartSequentialColors` |

## Marks

- Bars: `marker_line_width=0`, `bargap` 0.25 to 0.35, thickness under 24px; axis from zero (`rangemode='tozero'`).
- Lines: `width=2`; markers only on annotated points; a second series is a lighter step of the accent hue or `muted`, and differs by `dash` too, so identity never rests on colour alone.
- Grid: 3 to 5 horizontal lines in `rule`, never dashed; no vertical grid on time series.
- One y-axis. Two units are two small charts (`make_subplots(cols=2, shared_yaxes=False)`), never `secondary_y`.
- No 3D, no shadows, no gradient fills (a sparkline's fade is the one exception).

## Colour

- Single series: the accent. Everything else: `muted` or a lightness ramp on the accent hue (L steps of 12 to 15%).
- Text never wears the data colour: titles, labels, annotations and tick text are ink or muted.
- Shaded context (a partial month, an off-hours band): `add_vrect` in `paper-2`, `line_width=0`, `layer='below'`, labelled in muted.

## Honesty

- Bars start at zero. A zoomed axis is annotated ("axis starts at 94%").
- `hovertemplate` names the measure and its unit and uses `:,d` or `:.1%`; `<extra></extra>` to drop the trace box.
- A partial period is shaded and labelled, never silently plotted as a drop.
- Title says what the chart shows; a `<sup>` subtitle carries the period and scope.
