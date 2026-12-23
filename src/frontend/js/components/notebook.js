// The teaching side of the London notebook: where the red pencil goes in the player's own line,
// the corrected sentence to write again, and the hints for a player who is stuck.
// Pure functions over the API's data, so they are tested without a browser (tests/notebook.test.mjs).

/**
 * Splits the player's text into plain parts and marked mistakes.
 * Each correction's `original` is looked up in the text (case-insensitive, longest first, without
 * overlaps); one the AI quoted differently is simply not marked, the margin note still shows it.
 * Returns [{ text, fix? }, …] whose texts join back into the original text.
 */
export function markMistakes(text, corrections) {
  const found = [];
  const lower = text.toLowerCase();
  // Longer quotes choose first: of "of" and "of take", the one that corrects more is marked. The
  // review cards do the same (engines/review.py)
  const longestFirst = [...corrections].sort((a, b) => (b.original?.trim().length ?? 0) - (a.original?.trim().length ?? 0));
  for (const fix of longestFirst) {
    const needle = fix.original?.trim().toLowerCase();
    if (!needle) continue;
    let from = 0;
    let at = lower.indexOf(needle, from);
    // The first place that does not overlap a mistake already marked
    while (at !== -1 && found.some((mark) => at < mark.end && at + needle.length > mark.start)) {
      from = at + 1;
      at = lower.indexOf(needle, from);
    }
    if (at !== -1) found.push({ start: at, end: at + needle.length, fix });
  }
  found.sort((a, b) => a.start - b.start);

  const parts = [];
  let cursor = 0;
  for (const mark of found) {
    if (mark.start > cursor) parts.push({ text: text.slice(cursor, mark.start) });
    parts.push({ text: text.slice(mark.start, mark.end), fix: mark.fix });
    cursor = mark.end;
  }
  if (cursor < text.length) parts.push({ text: text.slice(cursor) });
  return parts;
}

/** The player's line with every mistake that could be found replaced by its correction; null if none. */
export function correctedSentence(text, corrections) {
  const parts = markMistakes(text, corrections);
  if (!parts.some((part) => part.fix)) return null;
  return parts.map((part) => (part.fix ? part.fix.corrected : part.text)).join("");
}

// How much of the corrected sentence must still be in the box for the message to be practice
const PRACTICE_SHARE = 0.8;
// The message must also be mostly that sentence: more new words than kept ones make it the player's own
const OWN_WORDS_SHARE = 0.5;

function words(text) {
  return text.toLowerCase().match(/[\p{L}\p{N}'’]+/gu) ?? [];
}

/**
 * Whether a message only repeats the corrected sentence that "Write it correctly" put in the box
 * (#120). Small changes and a few added words keep it practice; a sentence of the player's own, or
 * the corrected one with a longer text of their own, does not count as one.
 * `corrected` is null when the player did not use the button.
 */
export function isPractice(text, corrected) {
  const expected = corrected ? words(corrected) : [];
  if (!expected.length) return false;
  const left = words(text);
  const total = left.length;
  let kept = 0;
  for (const word of expected) {
    const at = left.indexOf(word);
    if (at === -1) continue;
    left.splice(at, 1);
    kept += 1;
  }
  return kept / expected.length >= PRACTICE_SHARE && kept / total > OWN_WORDS_SHARE;
}

// Ways to start a sentence that practise each skill the game teaches
const STARTERS = {
  present_simple: ["I usually …", "Every morning I …", "I live …"],
  past_simple: ["Yesterday I …", "Last week I …", "When I arrived, I …"],
  question_formation: ["Where do you …?", "What time does …?", "Could you tell me …?"],
  prepositions: ["It's next to …", "It's behind …", "It's opposite …"],
  vocabulary_usage: ["I'd like …, please.", "Could I have …?", "That sounds …"],
};

// Ways to start on each goal of the quests, by the goal's id in the quest files. A goal with the same
// id in two quests (greet, describe_location, …) has starters that fit both. Every goal must have its
// own (tests/notebook.test.mjs).
const GOAL_STARTERS = {
  greet: ["Hello! How …?", "Good morning, …", "Nice to meet you, …"],
  introduce_yourself: ["My name is …", "I'm from …", "I'm a …"],
  describe_routine: ["Every morning I …", "I usually …", "After work I …"],
  order: ["I'd like …, please.", "Could I have …?", "Can I get …?"],
  answer_preference: ["I'd like it with …", "I prefer …", "No …, thank you."],
  describe_location: ["It's next to …", "It's behind …", "It's opposite …"],
  ask_the_way: ["Where can I find …?", "Excuse me, where is …?", "Could you tell me where …?"],
  buy_something: ["I'd like to buy …", "How much is …?", "I need it because …"],
  ask_price: ["How much is …?", "Does the rent include …?", "Could you tell me how much …?"],
  ask_details: ["How many rooms …?", "Are the bills …?", "What are the neighbours …?"],
  describe_needs: ["I need …", "I'm looking for …", "It's important for me to …"],
  ask_dates: ["When do they want to …?", "How long are they …?", "What dates …?"],
  ask_people_and_budget: ["How many people …?", "How much do they want to …?", "What is their …?"],
  ask_preferences: ["Does she like …?", "Does she prefer …?", "What does she …?"],
  suggest_trip: ["I think they should …", "How about …?", "They could go to …"],
  explain_tasks: ["A customer assistant …", "Every day they …", "They also help …"],
  help_customer: ["The trip costs …", "The trip starts on …", "The price includes …"],
  describe_week: ["On weekdays I usually …", "I start work at …", "In the evening I …"],
  say_how_often: ["I always …", "I sometimes …", "I never …"],
  agree_house_rule: ["Let's agree that …", "I can take out …", "We should be quiet after …"],
  describe_experience: ["In my last job I …", "I worked as …", "I was responsible for …"],
  explain_motivation: ["I want to work here because …", "I'm interested in …", "I would like to …"],
  describe_yesterday: ["Yesterday I went …", "I saw …", "When I arrived, I …"],
  ask_questions: ["When did you last …?", "Where did you …?", "Did you …?"],
  suggest_next_step: ["You could …", "Why don't you …?", "Let's …"],
  arrange_stall: ["Put the tables …", "The flowers can go next to …", "Let's put the price board …"],
  describe_flowers: ["These flowers are …", "This plant has …", "They smell …"],
  give_festival_tips: ["You can find the music …", "The food is next to …", "The children's corner is …"],
};
// Every goal is done: ways to end the conversation
const GOODBYE_STARTERS = ["Thank you for …", "It was nice to …", "See you …"];

/** Starters for the next goal (null when all are done); a goal without its own gets the skills' ones. */
export function goalStarters(goal, skills) {
  if (!goal) return GOODBYE_STARTERS;
  return GOAL_STARTERS[goal.id] ?? sentenceStarters(skills);
}

/** Up to `limit` sentence starters for the quest's target skills, in their order, without repeats. */
export function sentenceStarters(skills, limit = 4) {
  const starters = [];
  // One from each skill first, so every skill of the quest is represented
  for (let round = 0; starters.length < limit && round < 3; round += 1) {
    for (const skill of skills) {
      const starter = STARTERS[skill]?.[round];
      if (starter && !starters.includes(starter) && starters.length < limit) starters.push(starter);
    }
  }
  return starters;
}

/** The text a starter puts in the reply box: what comes before its "…", ready to go on typing. */
export function starterText(starter) {
  return starter.split("…")[0];
}

/** The first goal that is not met yet, or null when all are done. */
export function nextGoal(objectives) {
  return objectives.find((objective) => !objective.met) ?? null;
}
