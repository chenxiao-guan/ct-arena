<script lang="ts">
  // Step two of the attached-card board answer: the player has clicked a
  // Pokemon, this lists only the cards attached to THAT one. Compact by
  // design — the board stays visible behind it so another Pokemon is one
  // click away.
  import CardTile from '../CardTile.svelte';
  import SelectableCard from './primitives/SelectableCard.svelte';
  import type { DecisionOptionView } from '../../game/types';

  type Props = {
    title: string;
    caption: string;
    options: DecisionOptionView[];
    resolving?: boolean;
    onselect: (index: number) => void;
    onback: () => void;
  };

  let { title, caption, options, resolving = false, onselect, onback }: Props = $props();
</script>

<div class="attached-pick">
  <div class="attached-pick-head">
    <strong>{title}</strong>
    <span class="attached-pick-caption">{caption}</span>
    <button type="button" class="attached-pick-back" onclick={onback}>choose a different Pokemon</button>
  </div>
  <div class="attached-pick-grid">
    {#each options as option (option.index)}
      <SelectableCard
        disabled={resolving}
        title={option.label}
        onclick={() => onselect(option.index)}
      >
        <span data-testid={`attached-option-${option.index}`} class="attached-pick-tile">
          <CardTile card={option.card} compact />
        </span>
      </SelectableCard>
    {/each}
  </div>
</div>

<style>
  .attached-pick {
    display: grid;
    gap: 8px;
    padding: 10px 14px 12px;
    border-radius: var(--radius-md);
    border: 1px solid var(--surface-glass-border);
    background: var(--surface-glass-bg);
    box-shadow: var(--surface-glass-shadow);
    backdrop-filter: blur(var(--backdrop-blur));
  }

  .attached-pick-head {
    display: flex;
    align-items: baseline;
    justify-content: center;
    gap: 8px;
    flex-wrap: wrap;
    text-align: center;
  }

  .attached-pick-head strong {
    color: var(--text-primary);
    font-size: 14px;
  }

  .attached-pick-caption {
    color: var(--text-secondary);
    font-size: 12px;
    font-weight: 700;
  }

  .attached-pick-back {
    display: inline;
    min-height: 0;
    margin: 0;
    padding: 0;
    border: 0;
    border-radius: 0;
    background: none;
    box-shadow: none;
    color: var(--text-secondary);
    font-size: 11px;
    font-weight: 700;
    text-decoration: underline;
    cursor: pointer;
  }

  .attached-pick-back:hover {
    color: var(--text-primary);
  }

  .attached-pick-grid {
    display: flex;
    justify-content: center;
    gap: 10px;
    flex-wrap: wrap;
  }

  .attached-pick-grid :global(.selectable-card) {
    width: clamp(64px, 6vw, 84px);
  }

  .attached-pick-tile {
    display: block;
    width: 100%;
  }
</style>
