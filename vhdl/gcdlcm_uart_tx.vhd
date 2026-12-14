-- gcdlcm_uart_tx.vhd
-- Modul TX UART untuk GCD-LCM Machine
-- Derived from EL2102 PSisDig Modul 4

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity gcdlcm_uart_tx is
    port (
        i_CLOCK    : in std_logic;
        i_BAUD_SEL : in std_logic_vector(1 downto 0);
        i_START    : in std_logic;
        o_BUSY     : out std_logic;
        i_DATA     : in std_logic_vector(7 downto 0);
        o_TX_LINE  : out std_logic := '1'
    );
end gcdlcm_uart_tx;

architecture behavior of gcdlcm_uart_tx is

    constant C_CLOCK_FREQ_HZ : integer := 50000000;
    constant C_OVERSAMPLE_RATE : integer := 16;

    function baud_rate(sel : std_logic_vector(1 downto 0)) return integer is
    begin
        case sel is
            when "00" => return 9600;
            when "01" => return 38400;
            when "10" => return 115200;
            when "11" => return 921600;
            when others => return 9600;
        end case;
    end function;

    signal sample_phase          : integer range 0 to C_CLOCK_FREQ_HZ - 1 := 0;
    signal active_baud           : integer range 9600 to 921600 := 9600;
    signal r_OVERSAMPLE_COUNT    : integer range 0 to C_OVERSAMPLE_RATE - 1 := 0;
    signal r_INDEX               : integer range 0 to 9 := 0;
    signal r_DATA_BUFFER         : std_logic_vector(9 downto 0) := (others => '1');
    signal s_TRANSMITTING_FLAG   : std_logic := '0';
    signal s_STOP_BIT_WAIT       : std_logic := '0';

begin
    process(i_CLOCK) begin
        if(rising_edge(i_CLOCK)) then
            if(s_TRANSMITTING_FLAG = '0') then
                o_BUSY <= '0';
            end if;

            if(s_TRANSMITTING_FLAG = '0' and i_START = '1') then
                r_DATA_BUFFER(0)            <= '0'; -- STARTBIT
                r_DATA_BUFFER(8 downto 1)   <= i_DATA;
                r_DATA_BUFFER(9)            <= '1'; -- STOPBIT
                s_TRANSMITTING_FLAG         <= '1';
                o_BUSY                      <= '1';
                sample_phase                <= 0;
                active_baud                 <= baud_rate(i_BAUD_SEL);
                r_OVERSAMPLE_COUNT          <= 0;
                r_INDEX                     <= 0;
                s_STOP_BIT_WAIT             <= '0';
            end if;

            if(s_TRANSMITTING_FLAG = '1') then
                if sample_phase + active_baud * C_OVERSAMPLE_RATE >= C_CLOCK_FREQ_HZ then
                    sample_phase <= sample_phase + active_baud * C_OVERSAMPLE_RATE - C_CLOCK_FREQ_HZ;

                    if(r_OVERSAMPLE_COUNT < C_OVERSAMPLE_RATE - 1) then
                        r_OVERSAMPLE_COUNT <= r_OVERSAMPLE_COUNT + 1;
                    else
                        r_OVERSAMPLE_COUNT <= 0;
                    end if;

                    if(r_OVERSAMPLE_COUNT = C_OVERSAMPLE_RATE / 2 - 1) then
                        if(s_STOP_BIT_WAIT = '1') then
                            s_TRANSMITTING_FLAG <= '0';
                            s_STOP_BIT_WAIT <= '0';
                            o_BUSY <= '0';
                            r_INDEX <= 0;
                            sample_phase <= 0;
                            r_OVERSAMPLE_COUNT <= 0;
                        else
                            o_TX_LINE <= r_DATA_BUFFER(r_INDEX);

                            if(r_INDEX < 9) then
                                r_INDEX <= r_INDEX + 1;
                            else
                                s_STOP_BIT_WAIT <= '1';
                            end if;
                        end if;
                    end if;
                else
                    sample_phase <= sample_phase + active_baud * C_OVERSAMPLE_RATE;
                end if;
            end if;
        end if;
    end process;
end behavior;