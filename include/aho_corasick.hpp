#pragma once

#include <cstddef>
#include <queue>
#include <unordered_map>
#include <vector>

struct AhoMatch {
    std::size_t pattern_id;
    std::size_t start;

    bool operator==(const AhoMatch&) const = default;
};

template <typename Sequence>
class AhoCorasick {
    using Symbol = typename Sequence::value_type;

    struct Node {
        std::unordered_map<Symbol, std::size_t> next;
        std::size_t failure = 0;
        std::size_t output_link = 0;
        std::vector<std::size_t> pattern_ids;
    };

    std::vector<Node> nodes{Node{}};
    std::vector<std::size_t> lengths;

    // Follow failure links until a transition exists or we reach the root.
    std::size_t advance(std::size_t state, Symbol symbol) const {
        while (true) {
            const auto edge = nodes[state].next.find(symbol);
            if (edge != nodes[state].next.end()) {
                return edge->second;
            }
            if (state == 0) {
                return 0;
            }
            state = nodes[state].failure;
        }
    }

public:
    explicit AhoCorasick(const std::vector<Sequence>& patterns) {
        // 1. Build the trie. Node 0 is the root.
        for (std::size_t id = 0; id < patterns.size(); ++id) {
            const auto& pattern = patterns[id];
            lengths.push_back(pattern.size());
            if (pattern.empty()) {
                continue;  // Same empty-pattern rule as KMP and BMH.
            }

            std::size_t state = 0;
            for (const auto symbol : pattern) {
                const auto edge = nodes[state].next.find(symbol);
                if (edge != nodes[state].next.end()) {
                    state = edge->second;
                } else {
                    const auto child = nodes.size();
                    nodes[state].next.emplace(symbol, child);
                    nodes.emplace_back();
                    state = child;
                }
            }
            nodes[state].pattern_ids.push_back(id);
        }

        // 2. Build failure and output links, one level at a time.
        std::queue<std::size_t> pending;
        for (const auto& edge : nodes[0].next) {
            pending.push(edge.second);
        }

        while (!pending.empty()) {
            const auto parent = pending.front();
            pending.pop();

            for (const auto& [symbol, child] : nodes[parent].next) {
                const auto fallback = advance(nodes[parent].failure, symbol);
                nodes[child].failure = fallback;
                nodes[child].output_link = nodes[fallback].pattern_ids.empty()
                    ? nodes[fallback].output_link
                    : fallback;
                pending.push(child);
            }
        }
    }

    // 3. Scan the text and report every match, including overlaps.
    std::vector<AhoMatch> search(const Sequence& text) const {
        std::vector<AhoMatch> matches;
        std::size_t state = 0;

        for (std::size_t i = 0; i < text.size(); ++i) {
            state = advance(state, text[i]);

            for (auto node = state; node != 0; node = nodes[node].output_link) {
                for (const auto id : nodes[node].pattern_ids) {
                    matches.push_back({id, i + 1 - lengths[id]});
                }
            }
        }
        return matches;
    }
};
