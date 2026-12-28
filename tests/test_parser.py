"""Unit tests for Wikipedia Sports Table HTML parser."""

from promotion_tracker.parser import parse_standings_html


SAMPLE_HTML = """
<table class="wikitable" style="text-align:center;">
  <tr>
    <th>Pos</th>
    <th>Team<div class="navbar">v t e</div></th>
    <th>Pld</th>
    <th>W</th>
    <th>D</th>
    <th>L</th>
    <th>GF</th>
    <th>GA</th>
    <th>GD</th>
    <th>Pts</th>
    <th>Qualification or relegation</th>
  </tr>
  <tr>
    <td>1</td>
    <td><a href="/wiki/Arsenal_F.C.">Arsenal</a> (C)</td>
    <td>38</td><td>28</td><td>6</td><td>4</td><td>88</td><td>30</td><td>+58</td><td>90</td>
    <td rowspan="2">Qualification for the Champions League league phase</td>
  </tr>
  <tr>
    <td>2</td>
    <td><a href="/wiki/Sunderland_A.F.C.">Sunderland</a></td>
    <td>38</td><td>20</td><td>10</td><td>8</td><td>60</td><td>40</td><td>+20</td><td>70</td>
  </tr>
  <tr>
    <td>3</td>
    <td><a href="/wiki/AFC_Bournemouth">Bournemouth</a></td>
    <td>38</td><td>19</td><td>9</td><td>10</td><td>58</td><td>44</td><td>+14</td><td>66</td>
    <td>Qualification for the Europa League league phase</td>
  </tr>
  <tr>
    <td>4</td>
    <td><a href="/wiki/Crystal_Palace_F.C.">Crystal Palace</a></td>
    <td>38</td><td>17</td><td>11</td><td>10</td><td>52</td><td>45</td><td>+7</td><td>62</td>
    <td>Qualification for the Conference League play-off round</td>
  </tr>
  <tr>
    <td>5</td>
    <td><a href="/wiki/Everton_F.C.">Everton</a></td>
    <td>38</td><td>14</td><td>10</td><td>14</td><td>45</td><td>45</td><td>0</td><td>48<sup>[a]</sup></td>
    <td>Excluded from European competitions</td>
  </tr>
  <tr><td>6</td><td><a href="/wiki/Club_6">Club 6</a></td><td>38</td><td>12</td><td>12</td><td>14</td><td>40</td><td>42</td><td>−2</td><td>48</td><td></td></tr>
  <tr><td>7</td><td><a href="/wiki/Club_7">Club 7</a></td><td>38</td><td>12</td><td>11</td><td>15</td><td>40</td><td>44</td><td>−4</td><td>47</td><td></td></tr>
  <tr><td>8</td><td><a href="/wiki/Club_8">Club 8</a></td><td>38</td><td>12</td><td>10</td><td>16</td><td>40</td><td>46</td><td>−6</td><td>46</td><td></td></tr>
  <tr><td>9</td><td><a href="/wiki/Club_9">Club 9</a></td><td>38</td><td>11</td><td>11</td><td>16</td><td>39</td><td>46</td><td>−7</td><td>44</td><td></td></tr>
  <tr><td>10</td><td><a href="/wiki/Club_10">Club 10</a></td><td>38</td><td>11</td><td>10</td><td>17</td><td>38</td><td>46</td><td>−8</td><td>43</td><td></td></tr>
  <tr><td>11</td><td><a href="/wiki/Club_11">Club 11</a></td><td>38</td><td>10</td><td>12</td><td>16</td><td>37</td><td>47</td><td>−10</td><td>42</td><td></td></tr>
  <tr><td>12</td><td><a href="/wiki/Club_12">Club 12</a></td><td>38</td><td>10</td><td>11</td><td>17</td><td>36</td><td>48</td><td>−12</td><td>41</td><td></td></tr>
  <tr><td>13</td><td><a href="/wiki/Club_13">Club 13</a></td><td>38</td><td>10</td><td>10</td><td>18</td><td>35</td><td>49</td><td>−14</td><td>40</td><td></td></tr>
  <tr><td>14</td><td><a href="/wiki/Club_14">Club 14</a></td><td>38</td><td>10</td><td>9</td><td>19</td><td>34</td><td>50</td><td>−16</td><td>39</td><td></td></tr>
  <tr><td>15</td><td><a href="/wiki/Club_15">Club 15</a></td><td>38</td><td>9</td><td>11</td><td>18</td><td>33</td><td>51</td><td>−18</td><td>38</td><td></td></tr>
  <tr>
    <td>16</td>
    <td><a href="/wiki/VfL_Bochum">VfL Bochum</a> (O)</td>
    <td>38</td><td>9</td><td>10</td><td>19</td><td>32</td><td>52</td><td>−20</td><td>37</td>
    <td>Qualification for the relegation play-offs</td>
  </tr>
  <tr>
    <td>17</td>
    <td><a href="/wiki/Burnley_F.C.">Burnley</a> (R)</td>
    <td>38</td><td>7</td><td>8</td><td>23</td><td>29</td><td>65</td><td>−36</td><td>29</td>
    <td rowspan="2">Relegation to EFL Championship</td>
  </tr>
  <tr>
    <td>18</td>
    <td><a href="/wiki/Ipswich_Town_F.C.">Ipswich Town</a> (R)</td>
    <td>38</td><td>4</td><td>10</td><td>24</td><td>25</td><td>75</td><td>−50</td><td>22</td>
  </tr>
</table>
"""


def test_parse_standings_rowspan_flags_and_europe():
    rows = parse_standings_html(
        SAMPLE_HTML,
        tier="t1",
        league_id="premier_league",
        season="2025-26",
        start_year=2025,
    )
    assert len(rows) == 18

    # Rowspan propagation for UCL
    assert rows[0].team_display == "Arsenal"
    assert rows[0].wiki_champion is True
    assert rows[0].europe_competition == "UCL"
    assert rows[0].qualified_europe is True

    assert rows[1].team_display == "Sunderland"
    assert rows[1].wiki_club_title == "Sunderland A.F.C."
    assert rows[1].europe_competition == "UCL"
    assert rows[1].qualified_europe is True

    # UEL and UECL
    assert rows[2].europe_competition == "UEL"
    assert rows[3].europe_competition == "UECL"

    # Excluded from Europe + points footnote
    assert rows[4].points == 48
    assert rows[4].points_footnote is True
    assert rows[4].europe_competition == "NONE"
    assert rows[4].qualified_europe is False

    # Unicode minus sign in GD + Play-off winner NOT relegated
    assert rows[15].goal_difference == -20
    assert rows[15].wiki_playoff_winner is True
    assert rows[15].wiki_relegated is False

    # Rowspan relegation
    assert rows[16].wiki_relegated is True
    assert rows[17].wiki_relegated is True
    assert rows[17].goal_difference == -50
